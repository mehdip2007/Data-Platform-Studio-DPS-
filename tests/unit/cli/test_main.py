"""Tests for the CLI entry point.

Every test here builds its own registry and hands it to :func:`main`. That injection seam exists
precisely so these tests do not consult ``./plugins/``, ``~/.dps/plugins/`` or the distributions
installed on the machine running them - a CLI test whose result depends on the developer's home
directory is not a test of the CLI.

The one exception is :class:`TestDiscoveryWiring`, which checks that the flags build the search
path they claim to; it inspects the configuration rather than running discovery.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dps.cli.main import _build_parser, _sources_for, main
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import (
    EntryPointSource,
    FilesystemSource,
    PluginLoadFailure,
    PluginOrigin,
)

MINIMAL = "name: {name}\nversion: '0.1'\nmanifest_version: 1\ncategory: storage\n"


def write_plugin(root: Path, name: str, body: str | None = None) -> Path:
    plugin_dir = root / name
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "plugin.yaml").write_text(body or MINIMAL.format(name=name), encoding="utf-8")
    return plugin_dir


def registry_over(root: Path, strict: bool = False) -> Registry:
    """A hermetic registry that sees only ``root``."""
    return Registry(sources=[FilesystemSource([root], use_defaults=False)], strict=strict)


def empty_registry() -> Registry:
    return Registry(sources=[])


class TestPluginsList:
    def test_no_plugins_message(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["plugins", "list"], registry=empty_registry()) == 0
        assert "No plugins discovered" in capsys.readouterr().out

    def test_lists_a_plugin_with_its_source(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write_plugin(tmp_path, "myplugin")
        assert main(["plugins", "list"], registry=registry_over(tmp_path)) == 0
        out = capsys.readouterr().out
        assert "myplugin" in out
        assert "storage" in out
        assert "source: filesystem:" in out

    def test_reports_a_plugin_that_failed_to_load(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write_plugin(tmp_path, "good")
        write_plugin(tmp_path, "broken", "name: broken\n")
        assert main(["plugins", "list"], registry=registry_over(tmp_path)) == 0
        captured = capsys.readouterr()
        assert "good" in captured.out
        assert "plugin not loaded" in captured.err
        assert "broken" in captured.err

    def test_shadowing_is_shown(self, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
        local, user = tmp_path / "local", tmp_path / "user"
        write_plugin(local, "postgres")
        write_plugin(user, "postgres")
        registry = Registry(sources=[FilesystemSource([local, user], use_defaults=False)])
        assert main(["plugins", "list"], registry=registry) == 0
        out = capsys.readouterr().out
        assert "shadowed by" in out
        assert str(user) in out

    def test_help_shows_plugins_subcommand(self, capsys: pytest.CaptureFixture[str]) -> None:
        with pytest.raises(SystemExit) as exc_info:
            main(["--help"])
        assert exc_info.value.code == 0
        assert "plugins" in capsys.readouterr().out

    def test_bare_invocation_prints_help(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main([]) == 0
        assert "usage" in capsys.readouterr().out.lower()


class TestPluginsShow:
    def test_prints_every_declared_field(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        plugin = write_plugin(
            tmp_path,
            "rich",
            "name: rich\nversion: '2.1'\nmanifest_version: 1\ncategory: warehouse\n"
            "profile: olap\nrequires_dps: '>=0.1'\npython_module: rich_rules\n"
            "settings_schema: settings.json\ntemplates:\n  docker-compose: t.j2\n",
        )
        (plugin / "settings.json").write_text('{"type": "object"}', encoding="utf-8")
        (plugin / "t.j2").write_text("x", encoding="utf-8")

        assert main(["plugins", "show", "rich"], registry=registry_over(tmp_path)) == 0
        out = capsys.readouterr().out
        for expected in (
            "name: rich",
            "version: 2.1",
            "category: warehouse",
            "profile: olap",
            "requires_dps: >=0.1",
            "python_module: rich_rules",
            "settings_schema: settings.json",
            "docker-compose: t.j2",
        ):
            assert expected in out, expected

    def test_marks_an_unknown_profile_as_such(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write_plugin(
            tmp_path,
            "vec",
            "name: vec\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "profile: vector-search\n",
        )
        assert main(["plugins", "show", "vec"], registry=registry_over(tmp_path)) == 0
        assert "unknown, treated as no hint" in capsys.readouterr().out

    def test_unknown_plugin_returns_error(self, capsys: pytest.CaptureFixture[str]) -> None:
        assert main(["plugins", "show", "nope"], registry=empty_registry()) == 1
        assert "no plugin named" in capsys.readouterr().err


class TestPluginsLint:
    def test_clean_plugin_set_passes(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write_plugin(tmp_path, "fine")
        assert main(["plugins", "lint"], registry=registry_over(tmp_path)) == 0
        assert "no problems found" in capsys.readouterr().out

    def test_load_failure_fails_the_lint(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write_plugin(tmp_path, "broken", "name: broken\n")
        assert main(["plugins", "lint"], registry=registry_over(tmp_path)) == 1
        assert "plugin not loaded" in capsys.readouterr().err

    def test_unknown_profile_fails_the_lint(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """The reporting ADR-0006 relies on to keep the open enum from fragmenting silently."""
        write_plugin(
            tmp_path,
            "vec",
            "name: vec\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "profile: vector-search\n",
        )
        assert main(["plugins", "lint"], registry=registry_over(tmp_path)) == 1
        assert "vector-search" in capsys.readouterr().err


class TestStrictMode:
    def test_strict_turns_a_load_failure_into_an_error_exit(
        self, tmp_path: Path, capsys: pytest.CaptureFixture[str]
    ) -> None:
        write_plugin(tmp_path, "broken", "name: broken\n")
        registry = registry_over(tmp_path, strict=True)
        assert main(["plugins", "list", "--strict-plugins"], registry=registry) == 1
        assert "strict-plugins" in capsys.readouterr().err

    def test_without_strict_the_same_set_is_usable(self, tmp_path: Path) -> None:
        write_plugin(tmp_path, "broken", "name: broken\n")
        assert main(["plugins", "list"], registry=registry_over(tmp_path)) == 0


class TestDiscoveryWiring:
    """The flags build the search path they advertise."""

    def test_plugin_path_entries_come_first(self) -> None:
        args = _build_parser().parse_args(
            ["plugins", "list", "--plugin-path", "/one", "--plugin-path", "/two"]
        )
        source = _sources_for(args)[0]
        assert isinstance(source, FilesystemSource)
        assert source.search_dirs()[:2] == (Path("/one"), Path("/two"))

    def test_defaults_are_searched_when_no_flag_is_given(self) -> None:
        source = _sources_for(_build_parser().parse_args(["plugins", "list"]))[0]
        assert isinstance(source, FilesystemSource)
        assert Path.cwd() / "plugins" in source.search_dirs()

    def test_filesystem_is_searched_before_entry_points(self) -> None:
        sources = _sources_for(_build_parser().parse_args(["plugins", "list"]))
        assert isinstance(sources[0], FilesystemSource)
        assert isinstance(sources[1], EntryPointSource)

    def test_every_subcommand_accepts_the_common_flags(self) -> None:
        parser = _build_parser()
        for argv in (
            ["plugins", "list", "--strict-plugins"],
            ["plugins", "lint", "--plugin-path", "/x"],
            ["plugins", "show", "pg", "--strict-plugins"],
        ):
            assert parser.parse_args(argv) is not None


class TestFailureRendering:
    def test_a_failure_renders_source_and_reason(self) -> None:
        failure = PluginLoadFailure(
            source="entrypoint:ghost", origin=PluginOrigin.ENTRY_POINT, reason="not importable"
        )
        assert str(failure) == "entrypoint:ghost: not importable"
