"""Tests for ``dps deploy``, ``dps status`` and ``dps teardown``.

Every test injects a registry over the checked-in plugins and a fake runner, so nothing depends on
what is installed and nothing needs Docker (ADR-0021).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from dps.cli.main import main
from dps.deployment import ComposeResult
from tests.unit.deployment.fakes import BROKEN, SHOP, FakeRunner, real_registry

if TYPE_CHECKING:
    from pathlib import Path

SECRET = "s3cret-value-never-printed"


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)


def _project(tmp_path: Path, body: str = SHOP) -> str:
    path = tmp_path / "shop.yaml"
    path.write_text(body, encoding="utf-8")
    return str(path)


def _run(argv: list[str], runner: FakeRunner) -> int:
    return main(argv, registry=real_registry(), runner=runner)


class TestDeploy:
    def test_deploys_into_the_default_directory(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("POSTGRES_PASSWORD", SECRET)
        runner = FakeRunner(result=ComposeResult(0, "Container shop-db-1 Started\n", ""))

        assert _run(["deploy", _project(tmp_path)], runner) == 0

        out, err = capsys.readouterr()
        assert (tmp_path / ".dps" / "deploy" / "shop" / "docker-compose.yml").is_file()
        assert "Container shop-db-1 Started" in out
        assert "deployed shop" in out
        assert SECRET not in out + err
        assert runner.calls[0].args[-3:] == ("up", "-d", "--remove-orphans")

    def test_dir_and_env_file_are_honoured(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        env_file = tmp_path / "secrets.env"
        env_file.write_text(f"POSTGRES_PASSWORD={SECRET}\n", encoding="utf-8")
        runner = FakeRunner()

        code = _run(
            ["deploy", _project(tmp_path), "--dir", "here", "--env-file", str(env_file)], runner
        )

        assert code == 0
        assert (tmp_path / "here" / "docker-compose.yml").is_file()
        assert "--env-file" in runner.calls[0].args
        assert SECRET not in "".join(capsys.readouterr())

    def test_a_missing_env_file_is_refused(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runner = FakeRunner()
        code = _run(["deploy", _project(tmp_path), "--env-file", "nope.env"], runner)
        assert code == 1
        assert "no env file at nope.env" in capsys.readouterr().err
        assert runner.calls == []

    def test_a_dry_run_prints_the_command(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("POSTGRES_PASSWORD", SECRET)
        runner = FakeRunner()
        assert _run(["deploy", _project(tmp_path), "--dry-run"], runner) == 0
        out = capsys.readouterr().out
        assert "dry run - would run: docker compose -p shop" in out
        assert runner.calls == []

    def test_missing_secrets_are_listed_by_key_and_component(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runner = FakeRunner()
        assert _run(["deploy", _project(tmp_path)], runner) == 1
        out, err = capsys.readouterr()
        assert "1 secret has no value" in err
        assert "POSTGRES_PASSWORD  (needed by db)" in err
        assert ".env.example" in out
        assert runner.calls == []

    def test_validation_errors_refuse_and_print_the_report(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["deploy", _project(tmp_path, BROKEN)], FakeRunner()) == 1
        captured = capsys.readouterr()
        assert "cannot deploy a project with validation errors" in captured.err
        assert "technology.unknown" in captured.out

    def test_docker_unavailable_says_why(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("POSTGRES_PASSWORD", SECRET)
        runner = FakeRunner(unavailable="the Docker daemon is not running")
        assert _run(["deploy", _project(tmp_path)], runner) == 1
        assert "cannot deploy: the Docker daemon is not running." in capsys.readouterr().err

    def test_compose_failure_passes_its_code_and_stderr_through(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("POSTGRES_PASSWORD", SECRET)
        runner = FakeRunner(result=ComposeResult(18, "", "pull access denied"))
        assert _run(["deploy", _project(tmp_path)], runner) == 18
        err = capsys.readouterr().err
        assert "pull access denied" in err
        assert "failed" in err

    def test_a_missing_project_file_is_reported(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert _run(["deploy"], FakeRunner()) == 1
        err = capsys.readouterr().err
        assert "no project file at dps.project.yaml" in err
        assert "create dps.project.yaml" in err

    def test_an_unreadable_project_file_is_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert _run(["deploy", _project(tmp_path, "name: [unclosed\n")], FakeRunner()) == 1
        assert "could not read" in capsys.readouterr().err

    def test_generation_problems_are_printed(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # dbt has no compose template: it is skipped and reported, postgres is still deployed.
        body = SHOP + "- id: models\n  technology: dbt\n  category: transformation\n"
        monkeypatch.setenv("POSTGRES_PASSWORD", SECRET)
        code = _run(["deploy", _project(tmp_path, body)], FakeRunner())
        err = capsys.readouterr().err
        assert "[models]" in err
        assert code == 0


class TestStatusAndTeardown:
    def test_status_passes_compose_output_and_code_through(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runner = FakeRunner(result=ComposeResult(0, "NAME  STATUS\nshop-db-1  Up", "note"))
        assert _run(["status", _project(tmp_path)], runner) == 0
        out, err = capsys.readouterr()
        assert "shop-db-1  Up" in out
        assert "note" in err
        assert runner.calls[0].args == ("-p", "shop", "ps")

    def test_teardown_keeps_volumes_and_says_so(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runner = FakeRunner()
        assert _run(["teardown", _project(tmp_path)], runner) == 0
        assert "volumes kept" in capsys.readouterr().out
        assert "--volumes" not in runner.calls[0].args

    def test_teardown_with_volumes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runner = FakeRunner()
        assert _run(["teardown", _project(tmp_path), "--volumes"], runner) == 0
        assert "volumes kept" not in capsys.readouterr().out
        assert runner.calls[0].args[-1] == "--volumes"

    def test_a_failed_teardown_prints_no_success(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runner = FakeRunner(result=ComposeResult(2, "", "error"))
        assert _run(["teardown", _project(tmp_path)], runner) == 2
        assert "tore down" not in capsys.readouterr().out

    def test_status_without_docker_says_why(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        runner = FakeRunner(unavailable="no docker")
        assert _run(["status", _project(tmp_path)], runner) == 1
        assert "dps: no docker." in capsys.readouterr().err
