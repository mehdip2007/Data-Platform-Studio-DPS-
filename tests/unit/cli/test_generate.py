"""Tests for ``dps generate``.

Hermetic like the rest of the CLI tests: every one injects its own registry, so the result does
not depend on what is installed on the machine running them.

Shared fixtures (``HEALTHY``, ``LONELY_KAFKA``, ``write_project``, ``empty_registry``,
``plugins_for``, ``registry_over``, ``plugins_with_compose_template``) are imported from
``test_validate`` rather than duplicated.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from dps.cli.main import DEFAULT_PROJECT_FILE, main
from tests.unit.cli.test_validate import (
    HEALTHY,
    LONELY_KAFKA,
    PORT_CLASH,
    empty_registry,
    plugins_for,
    plugins_with_compose_template,
    registry_over,
    write_project,
)


class TestExitCodes:
    def test_clean_project_with_templates_exits_zero(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        write_project(tmp_path, HEALTHY)
        plugins_root = tmp_path / "plugins"
        monkeypatch.setenv("DPS_PLUGIN_PATH", str(plugins_root))
        registry = plugins_with_compose_template(
            plugins_root, kafka="streaming", producer="processing", consumer="processing"
        )
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(tmp_path / "out")],
            registry=registry,
        )
        assert exit_code == 0
        assert (tmp_path / "out" / "docker-compose.yml").is_file()

    def test_validation_errors_block_generation_with_capture(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        write_project(tmp_path, PORT_CLASH)
        registry = plugins_for(tmp_path / "plugins", alpha="processing", beta="processing")
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(tmp_path / "out")],
            registry=registry,
        )
        assert exit_code == 1
        assert not (tmp_path / "out" / "docker-compose.yml").exists()
        err = capsys.readouterr().err
        assert "validation errors" in err

    def test_no_templates_at_all_exits_one(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # LONELY_KAFKA validates with only warnings, so it passes the hard gate — but with no
        # templates installed, the generator has nothing to render.
        write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(tmp_path / "out")],
            registry=registry,
        )
        assert exit_code == 1
        err = capsys.readouterr().err
        assert "nothing was generated" in err

    def test_templates_for_some_components_only_still_exits_zero(
        self,
        tmp_path: Path,
    ) -> None:
        # HEALTHY has kafka + producer + consumer. Only kafka has a template; the other two are
        # reported as problems but the run still produces an artifact.
        write_project(tmp_path, HEALTHY)
        plugins_dir = tmp_path / "plugins"
        # kafka gets a template; producer and consumer get bare plugins (validate, no fragment).
        plugins_with_compose_template(plugins_dir, kafka="streaming")
        for tech, cat in [("producer", "processing"), ("consumer", "processing")]:
            plugin_dir = plugins_dir / tech
            plugin_dir.mkdir(parents=True, exist_ok=True)
            (plugin_dir / "plugin.yaml").write_text(
                f"name: {tech}\nversion: '1'\nmanifest_version: 1\ncategory: {cat}\n",
                encoding="utf-8",
            )
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(tmp_path / "out")],
            registry=registry_over(plugins_dir),
        )
        assert exit_code == 0
        assert (tmp_path / "out" / "docker-compose.yml").is_file()


class TestOutput:
    def test_wrote_message_names_the_file(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        write_project(tmp_path, HEALTHY)
        registry = plugins_with_compose_template(
            tmp_path / "plugins",
            kafka="streaming",
            producer="processing",
            consumer="processing",
        )
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(tmp_path / "out")],
            registry=registry,
        )
        assert exit_code == 0
        out = capsys.readouterr().out
        assert "docker-compose.yml" in out

    def test_problems_go_to_stderr(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # HEALTHY + only kafka has a template. producer/consumer have plugins (so they validate)
        # but no templates → problems on stderr, exit 0 because kafka produced an artifact.
        write_project(tmp_path, HEALTHY)
        plugins_dir = tmp_path / "plugins"
        # kafka gets a template; producer/consumer get bare plugins
        plugins_with_compose_template(plugins_dir, kafka="streaming")
        for tech, cat in [("producer", "processing"), ("consumer", "processing")]:
            plugin_dir = plugins_dir / tech
            plugin_dir.mkdir(parents=True, exist_ok=True)
            (plugin_dir / "plugin.yaml").write_text(
                f"name: {tech}\nversion: '1'\nmanifest_version: 1\ncategory: {cat}\n",
                encoding="utf-8",
            )
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(tmp_path / "out")],
            registry=registry_over(plugins_dir),
        )
        assert exit_code == 0
        err = capsys.readouterr().err
        assert "producer" in err or "consumer" in err

    def test_default_project_file_hint(self, tmp_path: Path) -> None:
        # Running without a path argument and without a default file gives a helpful hint.
        cwd = Path.cwd()
        try:
            os.chdir(tmp_path)  # no dps.project.yaml here
            exit_code = main(["generate", "-o", str(tmp_path / "out")], registry=empty_registry())
            assert exit_code == 1
        finally:
            os.chdir(cwd)

    def test_output_dir_created_if_absent(self, tmp_path: Path) -> None:
        write_project(tmp_path, HEALTHY)
        registry = plugins_with_compose_template(
            tmp_path / "plugins",
            kafka="streaming",
            producer="processing",
            consumer="processing",
        )
        out_dir = tmp_path / "deeply" / "nested" / "output"
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(out_dir)],
            registry=registry,
        )
        assert exit_code == 0
        assert (out_dir / "docker-compose.yml").is_file()


class TestFileHandling:
    def test_missing_file(self, tmp_path: Path) -> None:
        exit_code = main(
            ["generate", str(tmp_path / "nonexistent.yaml"), "-o", str(tmp_path / "out")],
            registry=empty_registry(),
        )
        assert exit_code == 1

    def test_malformed_file_is_reported_not_a_traceback(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        bad = tmp_path / DEFAULT_PROJECT_FILE
        bad.write_text("name: [unterminated\n", encoding="utf-8")
        exit_code = main(
            ["generate", str(bad), "-o", str(tmp_path / "out")], registry=empty_registry()
        )
        assert exit_code == 1
        err = capsys.readouterr().err
        assert "could not read" in err

    def test_a_project_level_problem_has_no_bracketed_location(
        self,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # When nothing generates at all (no templates for any component), the project-level
        # problem has component_id=None and should print without a bracketed component prefix.
        write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        exit_code = main(
            ["generate", str(tmp_path / DEFAULT_PROJECT_FILE), "-o", str(tmp_path / "out")],
            registry=registry,
        )
        assert exit_code == 1
        err = capsys.readouterr().err
        # The project-level problem line should not start with "dps: ["
        lines = [line for line in err.splitlines() if line.startswith("dps:")]
        assert any("[" not in line for line in lines)
