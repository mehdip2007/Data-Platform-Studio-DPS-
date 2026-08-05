"""Tests for plugin discovery sources.

These are hermetic on purpose: every ``FilesystemSource`` here is built with
``use_defaults=False``, and every ``EntryPointSource`` reads a stubbed entry-point group. A
discovery test that consults the real ``~/.dps/plugins`` or the real installed distributions
passes or fails depending on the machine it runs on, which makes it worse than no test.
"""

from __future__ import annotations

import os
import sys
import textwrap
from collections.abc import Callable
from importlib.metadata import EntryPoint, EntryPoints
from pathlib import Path

import pytest

from dps.plugin_sdk import sources as sources_module
from dps.plugin_sdk.sources import (
    DiscoveredPlugin,
    EntryPointSource,
    FilesystemSource,
    PluginLoadFailure,
    PluginOrigin,
    PluginSource,
)

StubEntryPoints = Callable[..., None]
"""Installs a controlled ``dps.plugins`` entry-point group."""

Importable = Callable[[str, str], Path]
"""Writes an importable module and returns its directory."""

MINIMAL = "name: {name}\nversion: '0.1'\nmanifest_version: 1\ncategory: storage\n"


def write_plugin(root: Path, name: str, body: str | None = None) -> Path:
    """Create a plugin directory under ``root`` and return it."""
    plugin_dir = root / name
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "plugin.yaml").write_text(body or MINIMAL.format(name=name), encoding="utf-8")
    return plugin_dir


class TestFilesystemSourceIsHermetic:
    def test_use_defaults_false_scans_only_what_it_is_given(self, tmp_path: Path) -> None:
        source = FilesystemSource([tmp_path], use_defaults=False)
        assert source.search_dirs() == (tmp_path,)

    def test_defaults_include_cwd_home_and_env(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("DPS_PLUGIN_PATH", str(tmp_path))
        dirs = FilesystemSource().search_dirs()
        assert Path.cwd() / "plugins" in dirs
        assert Path.home() / ".dps" / "plugins" in dirs
        assert tmp_path in dirs

    def test_env_path_is_split_on_the_platform_separator(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        first, second = tmp_path / "a", tmp_path / "b"
        monkeypatch.setenv("DPS_PLUGIN_PATH", f"{first}{os.pathsep}{second}")
        dirs = FilesystemSource().search_dirs()
        assert first in dirs
        assert second in dirs

    def test_explicit_paths_come_before_the_defaults(self, tmp_path: Path) -> None:
        assert FilesystemSource([tmp_path]).search_dirs()[0] == tmp_path

    def test_satisfies_the_protocol(self) -> None:
        assert isinstance(FilesystemSource(), PluginSource)
        assert isinstance(EntryPointSource(), PluginSource)


class TestFilesystemDiscovery:
    def test_finds_a_plugin(self, tmp_path: Path) -> None:
        write_plugin(tmp_path, "postgres")
        (found,) = FilesystemSource([tmp_path], use_defaults=False).discover()
        assert isinstance(found, DiscoveredPlugin)
        assert found.manifest.name == "postgres"
        assert found.origin is PluginOrigin.FILESYSTEM
        assert str(tmp_path / "postgres") in found.source

    def test_yields_in_search_path_order(self, tmp_path: Path) -> None:
        first, second = tmp_path / "first", tmp_path / "second"
        write_plugin(first, "a")
        write_plugin(second, "b")
        source = FilesystemSource([first, second], use_defaults=False)
        names = [i.manifest.name for i in source.discover() if isinstance(i, DiscoveredPlugin)]
        assert names == ["a", "b"]

    def test_missing_directory_is_skipped(self, tmp_path: Path) -> None:
        source = FilesystemSource([tmp_path / "does-not-exist"], use_defaults=False)
        assert list(source.discover()) == []

    def test_a_file_is_not_a_plugin(self, tmp_path: Path) -> None:
        (tmp_path / "notadir.yaml").write_text("x", encoding="utf-8")
        assert list(FilesystemSource([tmp_path], use_defaults=False).discover()) == []

    def test_a_directory_without_a_manifest_is_not_a_plugin(self, tmp_path: Path) -> None:
        (tmp_path / "empty").mkdir()
        assert list(FilesystemSource([tmp_path], use_defaults=False).discover()) == []


class TestFilesystemFailuresAreReported:
    """One broken plugin must not hide the rest - and must not vanish either."""

    def test_broken_manifest_becomes_a_failure_not_a_skip(self, tmp_path: Path) -> None:
        write_plugin(tmp_path, "broken", "name: broken\n")  # missing required fields
        (item,) = FilesystemSource([tmp_path], use_defaults=False).discover()
        assert isinstance(item, PluginLoadFailure)
        assert item.plugin_dir == tmp_path / "broken"
        assert "version" in item.reason

    def test_unknown_category_becomes_a_failure(self, tmp_path: Path) -> None:
        write_plugin(
            tmp_path,
            "weird",
            "name: weird\nversion: '1'\nmanifest_version: 1\ncategory: teleportation\n",
        )
        (item,) = FilesystemSource([tmp_path], use_defaults=False).discover()
        assert isinstance(item, PluginLoadFailure)
        assert "closed" in item.reason

    def test_path_escape_is_reported_rather_than_silently_dropped(self, tmp_path: Path) -> None:
        write_plugin(
            tmp_path,
            "sneaky",
            "name: sneaky\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "settings_schema: ../../../etc/passwd\n",
        )
        (item,) = FilesystemSource([tmp_path], use_defaults=False).discover()
        assert isinstance(item, PluginLoadFailure)
        assert "outside the plugin directory" in item.reason

    def test_a_broken_plugin_does_not_hide_a_good_one(self, tmp_path: Path) -> None:
        write_plugin(tmp_path, "aaa-broken", "name: aaa-broken\n")
        write_plugin(tmp_path, "zzz-good")
        items = list(FilesystemSource([tmp_path], use_defaults=False).discover())
        assert len(items) == 2
        assert any(isinstance(i, DiscoveredPlugin) for i in items)
        assert any(isinstance(i, PluginLoadFailure) for i in items)

    def test_failure_renders_source_and_reason(self, tmp_path: Path) -> None:
        write_plugin(tmp_path, "broken", "name: broken\n")
        (item,) = FilesystemSource([tmp_path], use_defaults=False).discover()
        assert "broken" in str(item)


# --------------------------------------------------------------------------- #
# Entry-point discovery                                                       #
# --------------------------------------------------------------------------- #


@pytest.fixture
def stub_entry_points(monkeypatch: pytest.MonkeyPatch) -> StubEntryPoints:
    """Replace the ``dps.plugins`` entry-point group with a controlled set."""

    def install(*entries: EntryPoint) -> None:
        monkeypatch.setattr(
            sources_module, "entry_points", lambda: EntryPoints(entries), raising=True
        )

    return install


@pytest.fixture
def importable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Importable:
    """Write an importable module into a directory on ``sys.path`` and return its package dir."""
    package_root = tmp_path / "site"
    package_root.mkdir()
    monkeypatch.syspath_prepend(str(package_root))

    def write(module_name: str, body: str) -> Path:
        module_dir = package_root / module_name
        module_dir.mkdir(exist_ok=True)
        (module_dir / "__init__.py").write_text(textwrap.dedent(body), encoding="utf-8")
        monkeypatch.delitem(sys.modules, module_name, raising=False)
        return module_dir

    return write


def entry(name: str, value: str) -> EntryPoint:
    return EntryPoint(name=name, value=value, group=EntryPointSource.ENTRY_POINT_GROUP)


class TestEntryPointDiscovery:
    def test_callable_returning_the_plugin_directory(
        self, stub_entry_points: StubEntryPoints, importable: Importable, tmp_path: Path
    ) -> None:
        payload = write_plugin(tmp_path / "payload", "postgres")
        importable(
            "dps_plugin_pg",
            f"""
            from pathlib import Path
            def plugin_dir():
                return Path({str(payload)!r})
            """,
        )
        stub_entry_points(entry("dps-plugin-postgres", "dps_plugin_pg:plugin_dir"))

        (found,) = EntryPointSource().discover()
        assert isinstance(found, DiscoveredPlugin)
        assert found.manifest.name == "postgres"
        assert found.origin is PluginOrigin.ENTRY_POINT
        assert found.source == "entrypoint:dps-plugin-postgres"

    def test_callable_returning_a_string_path(
        self, stub_entry_points: StubEntryPoints, importable: Importable, tmp_path: Path
    ) -> None:
        payload = write_plugin(tmp_path / "payload", "kafka")
        importable("dps_plugin_kafka", f"def plugin_dir():\n    return {str(payload)!r}\n")
        stub_entry_points(entry("kafka", "dps_plugin_kafka:plugin_dir"))

        (found,) = EntryPointSource().discover()
        assert isinstance(found, DiscoveredPlugin)
        assert found.manifest.name == "kafka"

    def test_module_whose_file_locates_the_plugin(
        self, stub_entry_points: StubEntryPoints, importable: Importable
    ) -> None:
        module_dir = importable("dps_plugin_inline", "VALUE = 1\n")
        (module_dir / "plugin.yaml").write_text(MINIMAL.format(name="inline"), encoding="utf-8")
        stub_entry_points(entry("inline", "dps_plugin_inline"))

        (found,) = EntryPointSource().discover()
        assert isinstance(found, DiscoveredPlugin)
        assert found.manifest.name == "inline"

    def test_no_entry_points_yields_nothing(self, stub_entry_points: StubEntryPoints) -> None:
        stub_entry_points()
        assert list(EntryPointSource().discover()) == []

    def test_several_entry_points(
        self, stub_entry_points: StubEntryPoints, importable: Importable, tmp_path: Path
    ) -> None:
        for name in ("alpha", "beta"):
            payload = write_plugin(tmp_path / name, name)
            importable(f"dps_plugin_{name}", f"def plugin_dir():\n    return {str(payload)!r}\n")
        stub_entry_points(
            entry("alpha", "dps_plugin_alpha:plugin_dir"),
            entry("beta", "dps_plugin_beta:plugin_dir"),
        )
        found = list(EntryPointSource().discover())
        assert [f.manifest.name for f in found if isinstance(f, DiscoveredPlugin)] == [
            "alpha",
            "beta",
        ]


class TestEntryPointFailuresAreReported:
    def test_unimportable_entry_point(self, stub_entry_points: StubEntryPoints) -> None:
        stub_entry_points(entry("ghost", "dps_plugin_does_not_exist:plugin_dir"))
        (item,) = EntryPointSource().discover()
        assert isinstance(item, PluginLoadFailure)
        assert "could not be imported" in item.reason
        assert item.source == "entrypoint:ghost"

    def test_callable_that_raises(
        self, stub_entry_points: StubEntryPoints, importable: Importable
    ) -> None:
        importable(
            "dps_plugin_angry",
            "def plugin_dir():\n    raise RuntimeError('no payload shipped')\n",
        )
        stub_entry_points(entry("angry", "dps_plugin_angry:plugin_dir"))
        (item,) = EntryPointSource().discover()
        assert isinstance(item, PluginLoadFailure)
        assert "RuntimeError" in item.reason
        assert "no payload shipped" in item.reason

    def test_callable_returning_the_wrong_type(
        self, stub_entry_points: StubEntryPoints, importable: Importable
    ) -> None:
        importable("dps_plugin_confused", "def plugin_dir():\n    return 42\n")
        stub_entry_points(entry("confused", "dps_plugin_confused:plugin_dir"))
        (item,) = EntryPointSource().discover()
        assert isinstance(item, PluginLoadFailure)
        assert "int" in item.reason

    def test_entry_point_resolving_to_a_plain_value(
        self, stub_entry_points: StubEntryPoints, importable: Importable
    ) -> None:
        importable("dps_plugin_value", "PAYLOAD = 7\n")
        stub_entry_points(entry("value", "dps_plugin_value:PAYLOAD"))
        (item,) = EntryPointSource().discover()
        assert isinstance(item, PluginLoadFailure)
        assert "none of" in item.reason

    def test_directory_without_a_manifest(
        self, stub_entry_points: StubEntryPoints, importable: Importable, tmp_path: Path
    ) -> None:
        empty = tmp_path / "empty"
        empty.mkdir()
        importable("dps_plugin_empty", f"def plugin_dir():\n    return {str(empty)!r}\n")
        stub_entry_points(entry("empty", "dps_plugin_empty:plugin_dir"))
        (item,) = EntryPointSource().discover()
        assert isinstance(item, PluginLoadFailure)
        assert "no plugin.yaml" in item.reason

    def test_broken_manifest_behind_an_entry_point(
        self, stub_entry_points: StubEntryPoints, importable: Importable, tmp_path: Path
    ) -> None:
        payload = write_plugin(tmp_path / "payload", "broken", "name: broken\n")
        importable("dps_plugin_broken", f"def plugin_dir():\n    return {str(payload)!r}\n")
        stub_entry_points(entry("broken", "dps_plugin_broken:plugin_dir"))
        (item,) = EntryPointSource().discover()
        assert isinstance(item, PluginLoadFailure)
        assert item.plugin_dir == payload
