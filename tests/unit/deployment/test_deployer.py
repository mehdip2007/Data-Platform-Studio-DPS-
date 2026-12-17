"""The deployer's order of refusals, what it writes, and the Compose commands it builds."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.serialization import load_project
from dps.deployment import (
    COMPOSE_FILE,
    ENV_EXAMPLE_FILE,
    ComposeResult,
    Deployer,
    DeployStatus,
    default_directory,
)
from dps.generation import Generator
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import FilesystemSource
from dps.validation import Validator
from tests.unit.deployment.fakes import BROKEN, SHOP, FakeRunner, real_registry

if TYPE_CHECKING:
    from pathlib import Path

    from dps.core.model import Project

SECRET = "s3cret-value-never-printed"


def _deployer(runner: FakeRunner, registry: Registry | None = None) -> Deployer:
    registry = registry if registry is not None else real_registry()
    return Deployer(
        validator=Validator(catalog=registry, settings=registry, component_rules=registry),
        generator=Generator(templates=registry),
        runner=runner,
    )


def _load(tmp_path: Path, body: str) -> Project:
    path = tmp_path / "p.yaml"
    path.write_text(body, encoding="utf-8")
    return load_project(path)


class TestDeploy:
    def test_deploys_with_an_incremental_up_in_the_directory(self, tmp_path: Path) -> None:
        runner = FakeRunner()
        directory = tmp_path / "out"
        outcome = _deployer(runner).deploy(
            _load(tmp_path, SHOP), directory=directory, env={"POSTGRES_PASSWORD": SECRET}
        )

        assert outcome.status is DeployStatus.DEPLOYED
        assert (directory / COMPOSE_FILE).is_file()
        [call] = runner.calls
        assert call.args == (
            "-p",
            "shop",
            "-f",
            str((directory / COMPOSE_FILE).resolve()),
            "up",
            "-d",
            "--remove-orphans",
        )
        assert call.cwd == directory
        assert call.env["POSTGRES_PASSWORD"] == SECRET

    def test_writes_an_env_example_naming_keys_and_no_values(self, tmp_path: Path) -> None:
        directory = tmp_path / "out"
        _deployer(FakeRunner()).deploy(
            _load(tmp_path, SHOP), directory=directory, env={"POSTGRES_PASSWORD": SECRET}
        )
        example = (directory / ENV_EXAMPLE_FILE).read_text(encoding="utf-8")
        assert "POSTGRES_PASSWORD=\n" in example
        assert SECRET not in example
        assert SECRET not in (directory / COMPOSE_FILE).read_text(encoding="utf-8")

    def test_passes_the_env_file_to_compose_and_accepts_its_keys(self, tmp_path: Path) -> None:
        env_file = tmp_path / ".env"
        env_file.write_text(f"POSTGRES_PASSWORD={SECRET}\n", encoding="utf-8")
        runner = FakeRunner()
        outcome = _deployer(runner).deploy(
            _load(tmp_path, SHOP), directory=tmp_path / "out", env={}, env_file=env_file
        )
        assert outcome.status is DeployStatus.DEPLOYED
        args = runner.calls[0].args
        assert args[args.index("--env-file") + 1] == str(env_file.resolve())

    def test_a_compose_failure_is_reported_with_its_result(self, tmp_path: Path) -> None:
        runner = FakeRunner(result=ComposeResult(3, "", "pull access denied"))
        outcome = _deployer(runner).deploy(
            _load(tmp_path, SHOP), directory=tmp_path / "out", env={"POSTGRES_PASSWORD": "x"}
        )
        assert outcome.status is DeployStatus.COMPOSE_FAILED
        assert outcome.result == ComposeResult(3, "", "pull access denied")


class TestRefusals:
    def test_validation_errors_stop_before_anything_is_written(self, tmp_path: Path) -> None:
        runner = FakeRunner()
        directory = tmp_path / "out"
        outcome = _deployer(runner).deploy(_load(tmp_path, BROKEN), directory=directory, env={})
        assert outcome.status is DeployStatus.INVALID
        assert outcome.validation.errors
        assert not directory.exists()
        assert runner.calls == []
        assert runner.probes == 0

    def test_nothing_generated_stops_before_docker(self, tmp_path: Path) -> None:
        # postgres without its template: valid (the catalog knows it), but nothing renders.
        plugin = tmp_path / "plugins" / "postgres"
        plugin.mkdir(parents=True)
        (plugin / "plugin.yaml").write_text(
            "name: postgres\nversion: '1'\nmanifest_version: 1\ncategory: storage\n",
            encoding="utf-8",
        )
        registry = Registry(sources=[FilesystemSource([tmp_path / "plugins"], use_defaults=False)])
        runner = FakeRunner()
        outcome = _deployer(runner, registry).deploy(
            _load(tmp_path, SHOP), directory=tmp_path / "out", env={}
        )
        assert outcome.status is DeployStatus.NOTHING_GENERATED
        assert runner.calls == []

    def test_a_missing_secret_refuses_but_leaves_the_env_example(self, tmp_path: Path) -> None:
        runner = FakeRunner()
        directory = tmp_path / "out"
        outcome = _deployer(runner).deploy(_load(tmp_path, SHOP), directory=directory, env={})
        assert outcome.status is DeployStatus.MISSING_SECRETS
        assert [(s.key, s.component_id) for s in outcome.missing] == [("POSTGRES_PASSWORD", "db")]
        assert (directory / ENV_EXAMPLE_FILE).is_file()
        assert runner.calls == []
        assert runner.probes == 0

    def test_a_dry_run_reports_the_command_and_never_touches_docker(self, tmp_path: Path) -> None:
        runner = FakeRunner()
        outcome = _deployer(runner).deploy(
            _load(tmp_path, SHOP),
            directory=tmp_path / "out",
            env={"POSTGRES_PASSWORD": "x"},
            dry_run=True,
        )
        assert outcome.status is DeployStatus.DRY_RUN
        assert outcome.command[-3:] == ("up", "-d", "--remove-orphans")
        assert runner.calls == []
        assert runner.probes == 0

    def test_docker_unavailable_refuses_after_every_other_check(self, tmp_path: Path) -> None:
        runner = FakeRunner(unavailable="the Docker daemon is not running")
        outcome = _deployer(runner).deploy(
            _load(tmp_path, SHOP), directory=tmp_path / "out", env={"POSTGRES_PASSWORD": "x"}
        )
        assert outcome.status is DeployStatus.DOCKER_UNAVAILABLE
        assert outcome.unavailable == "the Docker daemon is not running"
        assert runner.calls == []


class TestStatusAndTeardown:
    def test_status_runs_ps_by_project_name(self, tmp_path: Path) -> None:
        runner = FakeRunner()
        outcome = _deployer(runner).status("shop", directory=tmp_path / "gone", env={})
        assert outcome.command == ("-p", "shop", "ps")
        assert runner.calls[0].args == ("-p", "shop", "ps")

    def test_status_uses_the_compose_file_when_it_is_there(self, tmp_path: Path) -> None:
        (tmp_path / COMPOSE_FILE).write_text("services: {}\n", encoding="utf-8")
        runner = FakeRunner()
        _deployer(runner).status("shop", directory=tmp_path, env={})
        assert runner.calls[0].cwd == tmp_path
        assert "-f" in runner.calls[0].args

    def test_teardown_keeps_volumes_by_default(self, tmp_path: Path) -> None:
        runner = FakeRunner()
        _deployer(runner).teardown("shop", directory=tmp_path, env={})
        assert runner.calls[0].args == ("-p", "shop", "down", "--remove-orphans")

    def test_teardown_deletes_volumes_only_when_asked(self, tmp_path: Path) -> None:
        runner = FakeRunner()
        _deployer(runner).teardown("shop", directory=tmp_path, env={}, volumes=True)
        assert runner.calls[0].args[-1] == "--volumes"

    def test_docker_unavailable_runs_nothing(self, tmp_path: Path) -> None:
        runner = FakeRunner(unavailable="no docker")
        outcome = _deployer(runner).teardown("shop", directory=tmp_path, env={})
        assert outcome.unavailable == "no docker"
        assert outcome.result is None
        assert runner.calls == []


def test_default_directory_is_under_dot_dps(tmp_path: Path) -> None:
    assert default_directory("shop", tmp_path) == tmp_path / ".dps" / "deploy" / "shop"
