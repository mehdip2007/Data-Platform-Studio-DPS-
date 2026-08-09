"""Tests for ``dps validate``.

Hermetic like the rest of the CLI tests: every one injects its own registry, so the result does
not depend on what is installed on the machine running them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dps.cli.main import DEFAULT_PROJECT_FILE, main
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import FilesystemSource

HEALTHY = """\
schema_version: 1
name: healthy
components:
- id: kafka
  technology: kafka
  category: streaming
- id: producer
  technology: producer
  category: processing
- id: consumer
  technology: consumer
  category: processing
connections:
- source: producer
  target: kafka
  role: writes-to
- source: consumer
  target: kafka
  role: reads-from
"""

LONELY_KAFKA = """\
schema_version: 1
name: lonely
components:
- id: kafka
  technology: kafka
  category: streaming
- id: app
  technology: app
  category: processing
connections:
- source: app
  target: kafka
  role: writes-to
"""

PORT_CLASH = """\
schema_version: 1
name: clash
components:
- id: alpha
  technology: alpha
  category: processing
  ports:
  - name: web
    container_port: 80
    host_port: 8080
- id: beta
  technology: beta
  category: processing
  ports:
  - name: web
    container_port: 80
    host_port: 8080
connections:
- source: alpha
  target: beta
  role: depends-on
"""


def write_project(root: Path, body: str, name: str = "dps.project.yaml") -> Path:
    path = root / name
    path.write_text(body, encoding="utf-8")
    return path


def empty_registry() -> Registry:
    """A registry that knows no plugins - so `technology.unknown` fires for everything."""
    return Registry(sources=[])


def registry_over(root: Path) -> Registry:
    return Registry(sources=[FilesystemSource([root], use_defaults=False)])


def plugins_for(root: Path, **categories: str) -> Registry:
    """A registry with a trivial plugin per technology, so technology.unknown stays quiet."""
    for technology, category in categories.items():
        plugin_dir = root / technology
        plugin_dir.mkdir(parents=True, exist_ok=True)
        (plugin_dir / "plugin.yaml").write_text(
            f"name: {technology}\nversion: '1'\nmanifest_version: 1\ncategory: {category}\n",
            encoding="utf-8",
        )
    return registry_over(root)


def plugins_with_compose_template(root: Path, **categories: str) -> Registry:
    """A registry with a plugin per technology that declares a docker-compose template.

    Each plugin's template renders a bare ``image: <technology>:latest`` fragment, which the
    generation engine will merge with the model-derived structural fields. Use this when a test
    needs the generator to actually produce output.
    """
    for technology, category in categories.items():
        plugin_dir = root / technology
        tmpl_dir = plugin_dir / "templates"
        tmpl_dir.mkdir(parents=True, exist_ok=True)
        (plugin_dir / "plugin.yaml").write_text(
            f"name: {technology}\n"
            f"version: '1'\n"
            f"manifest_version: 1\n"
            f"category: {category}\n"
            f"templates:\n"
            f"  docker-compose: templates/compose.yml.j2\n",
            encoding="utf-8",
        )
        (tmpl_dir / "compose.yml.j2").write_text(f"image: {technology}:latest\n", encoding="utf-8")
    return registry_over(root)


class TestExitCodes:
    def test_a_clean_project_exits_zero(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, HEALTHY)
        registry = plugins_for(
            tmp_path / "plugins",
            kafka="streaming",
            producer="processing",
            consumer="processing",
        )
        assert main(["validate", str(project)], registry=registry) == 0
        assert "no problems found" in capsys.readouterr().out

    def test_errors_exit_one(self, tmp_path: Path) -> None:
        project = write_project(tmp_path, HEALTHY)
        assert main(["validate", str(project)], registry=empty_registry()) == 1

    def test_warnings_alone_exit_zero(self, tmp_path: Path) -> None:
        """An incomplete architecture is not a failure."""
        project = write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        assert main(["validate", str(project)], registry=registry) == 0

    def test_warnings_as_errors_exits_one(self, tmp_path: Path) -> None:
        project = write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        assert main(["validate", str(project), "--warnings-as-errors"], registry=registry) == 1

    def test_warnings_as_errors_still_exits_zero_when_clean(self, tmp_path: Path) -> None:
        project = write_project(tmp_path, HEALTHY)
        registry = plugins_for(
            tmp_path / "plugins",
            kafka="streaming",
            producer="processing",
            consumer="processing",
        )
        assert main(["validate", str(project), "--warnings-as-errors"], registry=registry) == 0


class TestOutput:
    def test_issues_are_grouped_by_component_with_a_remedy(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, LONELY_KAFKA)
        registry = plugins_for(tmp_path / "plugins", kafka="streaming", app="processing")
        main(["validate", str(project)], registry=registry)
        out = capsys.readouterr().out
        assert "\nkafka\n" in out
        assert "W  deps.streaming-without-consumer" in out
        assert "-> Add a component that reads-from it" in out

    def test_a_conflict_is_listed_under_every_component_it_names(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, PORT_CLASH)
        registry = plugins_for(tmp_path / "plugins", alpha="processing", beta="processing")
        main(["validate", str(project)], registry=registry)
        out = capsys.readouterr().out
        assert out.count("ports.host-conflict") == 2, "once under alpha, once under beta"

    def test_the_summary_names_the_project(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, HEALTHY)
        main(["validate", str(project)], registry=empty_registry())
        assert "healthy: 3 errors" in capsys.readouterr().out

    def test_a_settings_path_is_shown(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        plugins = tmp_path / "plugins"
        plugin_dir = plugins / "widget"
        plugin_dir.mkdir(parents=True)
        (plugin_dir / "plugin.yaml").write_text(
            "name: widget\nversion: '1'\nmanifest_version: 1\ncategory: processing\n"
            "settings_schema:\n  type: object\n  properties:\n    size: {type: integer}\n",
            encoding="utf-8",
        )
        project = write_project(
            tmp_path,
            "schema_version: 1\nname: p\ncomponents:\n- id: w\n  technology: widget\n"
            "  category: processing\n  settings:\n    size: huge\n",
        )
        main(["validate", str(project)], registry=registry_over(plugins))
        assert "[size]" in capsys.readouterr().out


class TestFileHandling:
    def test_a_missing_file_is_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["validate", str(tmp_path / "absent.yaml")], registry=empty_registry()) == 1
        assert "no project file at" in capsys.readouterr().err

    def test_the_default_path_gets_a_hint(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.chdir(tmp_path)
        assert main(["validate"], registry=empty_registry()) == 1
        err = capsys.readouterr().err
        assert DEFAULT_PROJECT_FILE in err
        assert "pass a path" in err

    def test_the_default_path_is_used_when_present(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        write_project(tmp_path, HEALTHY, DEFAULT_PROJECT_FILE)
        monkeypatch.chdir(tmp_path)
        registry = plugins_for(
            tmp_path / "plugins",
            kafka="streaming",
            producer="processing",
            consumer="processing",
        )
        assert main(["validate"], registry=registry) == 0

    def test_a_malformed_file_is_reported_not_a_traceback(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(tmp_path, "name: [unclosed\n")
        assert main(["validate", str(project)], registry=empty_registry()) == 1
        err = capsys.readouterr().err
        assert "could not read" in err
        assert "Traceback" not in err

    def test_a_structurally_invalid_project_is_reported(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        project = write_project(
            tmp_path,
            "schema_version: 1\nname: p\nconnections:\n- source: a\n  target: b\n"
            "  role: depends-on\n",
        )
        assert main(["validate", str(project)], registry=empty_registry()) == 1
        assert "could not read" in capsys.readouterr().err


class TestPluginProblemsAreStillReported:
    def test_a_broken_plugin_is_reported_alongside_the_report(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        plugins = tmp_path / "plugins"
        broken = plugins / "broken"
        broken.mkdir(parents=True)
        (broken / "plugin.yaml").write_text("name: broken\n", encoding="utf-8")
        project = write_project(tmp_path, HEALTHY)

        main(["validate", str(project)], registry=registry_over(plugins))
        assert "plugin not loaded" in capsys.readouterr().err
