"""Tests for ``dps recommend``.

Hermetic like the rest of the CLI tests: every one injects its own registry, so the result does
not depend on what is installed on the machine running them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dps.cli.main import DEFAULT_PROJECT_FILE, main
from tests.unit.cli.test_validate import (
    HEALTHY,
    LONELY_KAFKA,
    empty_registry,
    plugins_for,
    registry_over,
    write_project,
)


class TestExitCodes:
    def test_a_project_with_a_fix_available_exits_zero(self, tmp_path: Path) -> None:
        project = write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        assert main(["recommend", str(project)], registry=registry) == 0

    def test_a_project_with_nothing_to_propose_exits_zero(self, tmp_path: Path) -> None:
        project = write_project(tmp_path, HEALTHY)
        registry = plugins_for(
            tmp_path / "plugins",
            kafka="streaming",
            producer="processing",
            consumer="processing",
        )
        assert main(["recommend", str(project)], registry=registry) == 0


class TestOutput:
    def test_a_suggestion_lists_its_id_summary_and_components(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        main(["recommend", str(project)], registry=registry)
        out = capsys.readouterr().out
        assert "recommend.connect-streaming-consumer:app:reads-from:kafka" in out
        assert "components: app, kafka" in out
        assert "accept one with: dps recommend --accept ID" in out

    def test_a_clean_project_reports_no_suggestions(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, HEALTHY)
        registry = plugins_for(
            tmp_path / "plugins",
            kafka="streaming",
            producer="processing",
            consumer="processing",
        )
        main(["recommend", str(project)], registry=registry)
        out = capsys.readouterr().out
        assert "no suggestions" in out
        assert "accept one with" not in out

    def test_a_broken_plugin_is_reported_alongside_the_report(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        plugins = tmp_path / "plugins"
        broken = plugins / "broken"
        broken.mkdir(parents=True)
        (broken / "plugin.yaml").write_text("name: broken\n", encoding="utf-8")
        project = write_project(tmp_path, HEALTHY)

        main(["recommend", str(project)], registry=registry_over(plugins))
        assert "plugin not loaded" in capsys.readouterr().err


class TestAccept:
    def test_accepting_a_suggestion_saves_the_project_and_reports_where(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        suggestion_id = "recommend.connect-streaming-consumer:app:reads-from:kafka"

        assert main(["recommend", str(project), "--accept", suggestion_id], registry=registry) == 0

        out = capsys.readouterr().out
        assert f"applied {suggestion_id!r}" in out
        assert str(project) in out
        assert "reads-from" in project.read_text(encoding="utf-8")

    def test_accepting_writes_to_the_output_path_when_given(self, tmp_path: Path) -> None:
        project = write_project(tmp_path, LONELY_KAFKA)
        output = tmp_path / "updated.yaml"
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        suggestion_id = "recommend.connect-streaming-consumer:app:reads-from:kafka"

        main(
            ["recommend", str(project), "--accept", suggestion_id, "-o", str(output)],
            registry=registry,
        )

        assert "reads-from" in output.read_text(encoding="utf-8")
        assert "reads-from" not in project.read_text(encoding="utf-8")

    def test_accepting_an_unknown_id_is_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")

        assert main(["recommend", str(project), "--accept", "no-such-id"], registry=registry) == 1

        err = capsys.readouterr().err
        assert "no suggestion 'no-such-id'" in err
        assert "dps recommend" in err


class TestFileHandling:
    def test_a_missing_file_is_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["recommend", str(tmp_path / "absent.yaml")], registry=empty_registry()) == 1
        assert "no project file at" in capsys.readouterr().err

    def test_the_default_path_gets_a_hint(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.chdir(tmp_path)
        assert main(["recommend"], registry=empty_registry()) == 1
        err = capsys.readouterr().err
        assert DEFAULT_PROJECT_FILE in err
        assert "pass a path" in err

    def test_a_malformed_file_is_reported_not_a_traceback(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, "name: [unclosed\n")
        assert main(["recommend", str(project)], registry=empty_registry()) == 1
        err = capsys.readouterr().err
        assert "could not read" in err
        assert "Traceback" not in err
