"""How DPS finds plugins: one model, two locations, behind one Protocol.

A plugin is a directory with a ``plugin.yaml`` manifest (ADR-0006). The registry collects plugins
from sources, each behind a :class:`PluginSource` Protocol:

- :class:`FilesystemSource` scans ``./plugins/``, ``~/.dps/plugins/``, and ``$DPS_PLUGIN_PATH``.
- :class:`EntryPointSource` reads ``[project.entry-points."dps.plugins"]`` from installed
  distributions, resolving each to the same plugin directory shape.

There is one author model (a directory with ``plugin.yaml``) and two ways to locate it. The entry
point is a distribution mechanism, not a second plugin type.

**Order is meaningful.** A source yields in precedence order - earlier beats later - and the
registry preserves that order when resolving conflicts. `FilesystemSource` therefore yields
``--plugin-path`` entries first, then ``./plugins``, then ``~/.dps/plugins``, then
``$DPS_PLUGIN_PATH``.

**Failure is never silent.** One broken plugin must not hide the rest, so a source that cannot load
a plugin yields a :class:`PluginLoadFailure` in its place rather than skipping it. The registry
collects these and the CLI reports them. Skipping quietly would reintroduce exactly the
invisibility that ADR-0006 rejected for shadowing.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from enum import StrEnum
from importlib.metadata import EntryPoint, entry_points
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from dps.plugin_sdk.errors import PluginSdkError
from dps.plugin_sdk.manifest import load_manifest

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator

    from dps.plugin_sdk.manifest import Manifest

__all__ = [
    "DiscoveredPlugin",
    "DiscoveryItem",
    "EntryPointSource",
    "FilesystemSource",
    "PluginLoadFailure",
    "PluginOrigin",
    "PluginSource",
]


class PluginOrigin(StrEnum):
    """Where a plugin came from.

    An enum rather than a bare string because the registry ranks origins to resolve conflicts, and
    a magic string compared with ``!=`` is how that ranking silently inverts.
    """

    FILESYSTEM = "filesystem"
    ENTRY_POINT = "entrypoint"


@dataclass(frozen=True, slots=True)
class DiscoveredPlugin:
    """A plugin found by a source, plus where it came from.

    Attributes:
        manifest: The parsed plugin manifest.
        source: A human-readable label naming where the plugin was found (for diagnostics:
            ``filesystem:./plugins/postgres`` or ``entrypoint:dps-plugin-postgres``).
        origin: Which discovery mechanism produced it. Filesystem wins conflicts (ADR-0006).
    """

    manifest: Manifest
    source: str
    origin: PluginOrigin


@dataclass(frozen=True, slots=True)
class PluginLoadFailure:
    """A plugin that was found but could not be loaded.

    Yielded in place of a :class:`DiscoveredPlugin` so that discovery continues past a broken
    plugin without the breakage disappearing. The registry collects these; ``dps plugins list``
    reports them.

    Attributes:
        source: The same human-readable label a successful discovery would have carried.
        origin: Which discovery mechanism found it.
        reason: Why it could not be loaded, phrased for a user rather than a stack trace.
        plugin_dir: The directory involved, when one is known.
    """

    source: str
    origin: PluginOrigin
    reason: str
    plugin_dir: Path | None = None

    def __str__(self) -> str:
        return f"{self.source}: {self.reason}"


DiscoveryItem = DiscoveredPlugin | PluginLoadFailure
"""What a source yields: a plugin, or an explanation of why there isn't one."""


@runtime_checkable
class PluginSource(Protocol):
    """Discovers plugins, yielding each one or the reason it could not be loaded.

    A Protocol rather than a base class, matching the two seams the core declares
    (``SettingsSchemaResolver``, ``TechnologyCatalog``): carrying state is no obstacle to
    structural typing, and an implementation should not have to inherit anything to qualify.
    """

    def discover(self) -> Iterator[DiscoveryItem]:
        """Yield every plugin this source can find, in precedence order."""
        ...


class FilesystemSource:
    """Discovers plugins from filesystem directories.

    Scans, in precedence order: ``paths`` (what ``--plugin-path`` supplies), then ``./plugins/``,
    ``~/.dps/plugins/``, and ``$DPS_PLUGIN_PATH``. Each direct subdirectory containing a
    ``plugin.yaml`` is a plugin.

    Args:
        paths: Directories to scan before the defaults.
        use_defaults: When ``False``, scan only ``paths`` - no current directory, no home
            directory, no environment variable. Tests and any hermetic caller need this: with the
            defaults always included, discovery depends on the machine it runs on.
    """

    def __init__(self, paths: Iterable[Path] | None = None, *, use_defaults: bool = True) -> None:
        self._paths = list(paths) if paths is not None else []
        self._use_defaults = use_defaults

    def search_dirs(self) -> tuple[Path, ...]:
        """Return the directories that will be scanned, in precedence order."""
        dirs: list[Path] = list(self._paths)
        if self._use_defaults:
            dirs.append(Path.cwd() / "plugins")
            dirs.append(Path.home() / ".dps" / "plugins")
            env_path = os.environ.get("DPS_PLUGIN_PATH")
            if env_path:
                # os.pathsep, not ":" - a Windows path carries a drive-letter colon.
                dirs.extend(Path(p) for p in env_path.split(os.pathsep) if p)
        return tuple(dirs)

    def discover(self) -> Iterator[DiscoveryItem]:
        """Yield every plugin found on the filesystem, in search-path order."""
        for search_dir in self.search_dirs():
            if not search_dir.is_dir():
                continue
            for child in sorted(search_dir.iterdir()):
                if not child.is_dir() or not (child / "plugin.yaml").is_file():
                    continue
                label = f"filesystem:{child}"
                try:
                    manifest = load_manifest(child)
                except PluginSdkError as exc:
                    yield PluginLoadFailure(
                        source=label,
                        origin=PluginOrigin.FILESYSTEM,
                        reason=str(exc),
                        plugin_dir=child,
                    )
                    continue
                yield DiscoveredPlugin(
                    manifest=manifest, source=label, origin=PluginOrigin.FILESYSTEM
                )


class EntryPointSource:
    """Discovers plugins declared by installed distributions.

    Reads the ``dps.plugins`` entry-point group. Each entry point resolves to a directory containing
    the same ``plugin.yaml`` shape - conventionally a callable returning the payload directory, so
    the wheel's contents are located by package code rather than guessed from metadata.
    """

    ENTRY_POINT_GROUP = "dps.plugins"

    def discover(self) -> Iterator[DiscoveryItem]:
        """Yield every plugin reachable through the ``dps.plugins`` entry-point group."""
        for entry in entry_points().select(group=self.ENTRY_POINT_GROUP):
            yield self._load_entry(entry)

    def _load_entry(self, entry: EntryPoint) -> DiscoveryItem:
        label = f"entrypoint:{entry.name}"
        try:
            resolved = entry.load()
        # Third-party import: anything at all can come out of it, and none of it should
        # abort discovery of the other plugins.
        except Exception as exc:
            return PluginLoadFailure(
                source=label,
                origin=PluginOrigin.ENTRY_POINT,
                reason=f"entry point could not be imported: {type(exc).__name__}: {exc}",
            )

        plugin_dir, problem = self._resolve_plugin_dir(resolved)
        if plugin_dir is None:
            return PluginLoadFailure(
                source=label, origin=PluginOrigin.ENTRY_POINT, reason=problem or "unknown error"
            )
        if not (plugin_dir / "plugin.yaml").is_file():
            return PluginLoadFailure(
                source=label,
                origin=PluginOrigin.ENTRY_POINT,
                reason=(
                    f"no plugin.yaml in the directory the entry point resolved to ({plugin_dir})"
                ),
                plugin_dir=plugin_dir,
            )
        try:
            manifest = load_manifest(plugin_dir)
        except PluginSdkError as exc:
            return PluginLoadFailure(
                source=label,
                origin=PluginOrigin.ENTRY_POINT,
                reason=str(exc),
                plugin_dir=plugin_dir,
            )
        return DiscoveredPlugin(manifest=manifest, source=label, origin=PluginOrigin.ENTRY_POINT)

    @staticmethod
    def _resolve_plugin_dir(resolved: object) -> tuple[Path | None, str | None]:
        """Resolve the payload directory from whatever an entry point loaded.

        Accepts the conventional shape (a callable returning the directory), a path-like object,
        or a module whose ``__file__`` locates the directory.

        Returns:
            A ``(directory, problem)`` pair; exactly one is ``None``.
        """
        if callable(resolved):
            try:
                # Call it, then fall through: a callable returning a path and a plain path are
                # the same thing once the call has happened.
                resolved = resolved()
            # Third-party code; see the note in _load_entry.
            except Exception as exc:
                return None, f"entry point callable raised {type(exc).__name__}: {exc}"

        if isinstance(resolved, Path):
            return resolved, None
        if isinstance(resolved, str):
            return Path(resolved), None

        # A module: its __file__ is a str, and the plugin directory is the one containing it.
        module_file = getattr(resolved, "__file__", None)
        if isinstance(module_file, str):
            return Path(module_file).parent, None

        return None, (
            f"entry point resolved to {type(resolved).__name__}, which is none of: a path to the "
            f"plugin directory, a callable returning one, or a module inside one"
        )
