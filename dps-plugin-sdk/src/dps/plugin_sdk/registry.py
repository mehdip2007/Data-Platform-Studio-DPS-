"""The plugin registry: discovery, conflict resolution, and the core-port implementations.

The registry collects items from one or more :class:`~dps.plugin_sdk.sources.PluginSource`
instances, resolves name conflicts (ADR-0006), and implements the three ports the core declares:

- :class:`~dps.core.ports.settings_schema.SettingsSchemaResolver` - answers settings-schema and
  validation questions by reading each plugin's declared JSON Schema.
- :class:`~dps.core.ports.technology_catalog.TechnologyCatalog` - answers technology-profile
  questions by projecting each plugin's manifest to a ``TechnologyProfile``.
- :class:`~dps.core.ports.templates.TemplateProvider` - answers template-source questions by
  reading each plugin's declared template files.

The registry is the only place the ``Plugin`` concept becomes real to the rest of the system. The
core never sees a ``Plugin``; it sees the projections the registry produces. Note that ``Registry``
does not inherit either Protocol - it satisfies them structurally, which is the whole point of
declaring them as Protocols.

**Conflict resolution.** Filesystem beats entry point; within one origin, whichever source yielded
first wins. Sources yield in precedence order, so "first wins" means "earlier search path wins" -
a project-local ``./plugins/postgres`` overrides a user-global one, which is the reason filesystem
discovery exists. Shadowing is recorded on the winner, never silent.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import jsonschema

from dps.core.issues import Issue, Severity
from dps.core.model.enums import StackCategory
from dps.core.ports.technology_catalog import TechnologyProfile
from dps.plugin_sdk.capability import load_plugin_rules
from dps.plugin_sdk.errors import (
    CapabilityModuleError,
    DuplicatePluginError,
    InvalidSettingsSchemaError,
    ManifestPathEscapeError,
    StrictModeError,
)
from dps.plugin_sdk.sources import (
    DiscoveredPlugin,
    EntryPointSource,
    FilesystemSource,
    PluginLoadFailure,
    PluginOrigin,
    PluginSource,
)

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping, Sequence
    from pathlib import Path

    from dps.core.model.component import Component
    from dps.core.ports.component_rules import RuleContext
    from dps.plugin_sdk.manifest import Manifest
    from dps.plugin_sdk.rules import PluginRules

__all__ = ["RegisteredPlugin", "Registry"]

#: Origin precedence. Lower sorts first, and the sort is stable, so equal origins keep the order
#: their source yielded them in.
_ORIGIN_RANK: dict[PluginOrigin, int] = {
    PluginOrigin.FILESYSTEM: 0,
    PluginOrigin.ENTRY_POINT: 1,
}


@dataclass(frozen=True, slots=True)
class RegisteredPlugin:
    """A plugin that has been discovered, de-duplicated, and resolved.

    Attributes:
        manifest: The parsed plugin manifest.
        source: Where the resolved plugin came from.
        origin: Which discovery mechanism produced it.
        shadowed_by: Sources that supplied a plugin with the same name but lost precedence.
            Empty when there was no conflict. Never silent (ADR-0006).
        warnings: Non-fatal problems with an otherwise usable plugin - an unrecognised ``profile``,
            for instance. Reported by ``dps plugins lint``; they do not prevent loading.
    """

    manifest: Manifest
    source: str
    origin: PluginOrigin
    shadowed_by: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()


class Registry:
    """The plugin registry.

    Args:
        sources: The discovery sources to draw from. Defaults to filesystem + entry-point sources,
            which is what the CLI uses. Pass an explicit list for hermetic behaviour.
        strict: When ``True``, both name conflicts and load failures are fatal instead of being
            reported. This is what ``--strict-plugins`` wires up: CI wants a broken or ambiguous
            plugin set to fail the build, where an interactive user wants to get work done.
    """

    def __init__(self, sources: Sequence[PluginSource] | None = None, strict: bool = False) -> None:
        self._sources: Sequence[PluginSource] = (
            sources if sources is not None else [FilesystemSource(), EntryPointSource()]
        )
        self._strict = strict
        self._plugins: dict[str, RegisteredPlugin] = {}
        self._schemas: dict[str, Mapping[str, object] | None] = {}
        self._failures: list[PluginLoadFailure] = []
        self._rules: dict[str, PluginRules | None] = {}
        self._loaded = False

    # ------------------------------------------------------------------ #
    # Discovery and conflict resolution                                  #
    # ------------------------------------------------------------------ #

    def load(self) -> None:
        """Discover plugins from all sources and resolve conflicts.

        Idempotent: the second call is a no-op. Call :meth:`reload` to pick up plugins installed
        since.

        Raises:
            DuplicatePluginError: In strict mode, when two sources supply the same plugin name.
            PluginSdkError: In strict mode, the first load failure encountered.
        """
        if self._loaded:
            return

        candidates: dict[str, list[DiscoveredPlugin]] = {}
        for source in self._sources:
            for item in source.discover():
                if isinstance(item, PluginLoadFailure):
                    self._failures.append(item)
                    continue
                candidates.setdefault(item.manifest.name, []).append(item)

        if self._strict and self._failures:
            first = self._failures[0]
            raise StrictModeError(first.source, first.reason)

        for name, group in candidates.items():
            if self._strict and len(group) > 1:
                raise DuplicatePluginError(name=name, sources=tuple(d.source for d in group))
            resolved = self._resolve_conflict(group)
            schema, schema_failure = self._load_schema(resolved.manifest)
            if schema_failure is not None:
                if self._strict:
                    raise StrictModeError(schema_failure.source, schema_failure.reason)
                self._failures.append(schema_failure)
            self._plugins[name] = resolved
            self._schemas[name] = schema

        self._loaded = True

    def reload(self) -> None:
        """Discard everything and discover again.

        A long-running process (the M6 backend) outlives a ``pip install``; a CLI invocation does
        not. Provided so the caching in :meth:`load` is an optimisation rather than a trap.
        """
        self._plugins.clear()
        self._schemas.clear()
        self._failures.clear()
        self._rules.clear()
        self._loaded = False
        self.load()

    @staticmethod
    def _resolve_conflict(group: list[DiscoveredPlugin]) -> RegisteredPlugin:
        """Rank by origin, keeping discovery order within an origin; record the losers."""
        ordered = sorted(group, key=lambda d: _ORIGIN_RANK.get(d.origin, len(_ORIGIN_RANK)))
        winner = ordered[0]
        resolved = RegisteredPlugin(
            manifest=winner.manifest,
            source=winner.source,
            origin=winner.origin,
            shadowed_by=tuple(d.source for d in ordered[1:]),
        )
        return replace(resolved, warnings=_warnings_for(winner.manifest))

    # ------------------------------------------------------------------ #
    # Inspection                                                         #
    # ------------------------------------------------------------------ #

    def plugins(self) -> tuple[RegisteredPlugin, ...]:
        """Return every resolved plugin, sorted by name for stable output."""
        self.load()
        return tuple(self._plugins[name] for name in sorted(self._plugins))

    def get(self, name: str) -> RegisteredPlugin | None:
        """Return one plugin by name, or ``None`` if it was not discovered."""
        self.load()
        return self._plugins.get(name)

    def load_failures(self) -> tuple[PluginLoadFailure, ...]:
        """Return every plugin that was found but could not be loaded.

        Empty is the healthy case. Non-empty means a plugin the user probably expects to be
        present is not, and the CLI is expected to say so - a skipped plugin that nothing reports
        is the failure mode ADR-0006 set out to prevent.
        """
        self.load()
        return tuple(self._failures)

    def __iter__(self) -> Iterator[RegisteredPlugin]:
        return iter(self.plugins())

    def __len__(self) -> int:
        self.load()
        return len(self._plugins)

    def __contains__(self, name: object) -> bool:
        self.load()
        return name in self._plugins

    # ------------------------------------------------------------------ #
    # SettingsSchemaResolver port                                        #
    # ------------------------------------------------------------------ #

    def schema_for(self, technology: str) -> Mapping[str, object] | None:
        """Return the JSON Schema describing a technology's settings, or ``None`` if unknown."""
        self.load()
        return self._schemas.get(technology)

    def validate_settings(
        self, technology: str, settings: Mapping[str, object]
    ) -> tuple[Issue, ...]:
        """Validate a settings mapping against the owning plugin's JSON Schema.

        Returns every issue found (not just the first), so a user can fix a form in one pass.
        An unknown technology is reported as an issue rather than silently accepted: the usual
        cause is a typo in ``Component.technology``, and returning "no problems" for a technology
        nothing knows about is the least useful possible answer.
        """
        self.load()
        if technology not in self._plugins:
            return (
                Issue(
                    rule="settings.unknown-technology",
                    message=(
                        f"no plugin provides technology {technology!r}, so its settings cannot be "
                        f"validated"
                    ),
                    remedy="Check the spelling, or install the plugin that provides it.",
                ),
            )
        schema = self._schemas.get(technology)
        if schema is None:
            return ()
        validator = jsonschema.Draft202012Validator(schema)
        errors = sorted(
            validator.iter_errors(dict(settings)),
            key=lambda e: [str(segment) for segment in e.absolute_path],
        )
        return tuple(
            Issue(
                rule="settings.schema",
                message=error.message,
                severity=Severity.ERROR,
                remedy=f"See the settings schema for {technology!r}: dps plugins show {technology}",
                path=_settings_path(error.absolute_path),
            )
            for error in errors
        )

    # ------------------------------------------------------------------ #
    # ComponentRuleProvider port                                         #
    # ------------------------------------------------------------------ #

    def issues_for(self, component: Component, context: RuleContext) -> tuple[Issue, ...]:
        """Run the owning plugin's own rules against a component.

        Never raises. A plugin whose rules will not load, or whose rules throw, is a defect in
        that plugin - reported as an issue against the component, so the user learns which plugin
        misbehaved, while validation of the rest of the project continues.
        """
        self.load()
        plugin = self._plugins.get(component.technology)
        if plugin is None or plugin.manifest.python_module is None:
            return ()

        try:
            rules = self._rules_for(plugin.manifest)
        except CapabilityModuleError as exc:
            return (_plugin_defect(component, "plugin.rules-unavailable", str(exc)),)
        if rules is None:  # pragma: no cover - guarded by the python_module check above
            return ()

        try:
            produced = rules.validate(component, context)
        except Exception as exc:
            return (
                _plugin_defect(
                    component,
                    "plugin.rule-raised",
                    f"the rules for {component.technology!r} raised "
                    f"{type(exc).__name__}: {exc}. A rule reports a problem by returning an "
                    f"issue, not by raising.",
                ),
            )
        return tuple(issue.located(component.id) for issue in produced)

    def _rules_for(self, manifest: Manifest) -> PluginRules | None:
        """Load and cache a plugin's rules. Raises CapabilityModuleError on any failure."""
        if manifest.name not in self._rules:
            self._rules[manifest.name] = load_plugin_rules(manifest)
        return self._rules[manifest.name]

    # ------------------------------------------------------------------ #
    # TechnologyCatalog port                                             #
    # ------------------------------------------------------------------ #

    def profile_for(self, technology: str) -> TechnologyProfile | None:
        """Project a plugin's manifest to the narrow profile the core is allowed to see."""
        plugin = self.get(technology)
        if plugin is None:
            return None
        return _profile(plugin)

    def technologies_in(self, category: StackCategory) -> tuple[TechnologyProfile, ...]:
        """Project every plugin declaring this category to its profile, sorted by name."""
        return tuple(
            _profile(plugin) for plugin in self.plugins() if plugin.manifest.category == category
        )

    # ------------------------------------------------------------------ #
    # TemplateProvider port                                              #
    # ------------------------------------------------------------------ #

    def template_for(self, technology: str, target: str) -> str | None:
        """Return a technology's declared template source for one artifact target.

        Unlike the settings schema, a declared-but-unreadable template is not collected as a load
        failure: it is read lazily, on demand, at generation time rather than eagerly at
        :meth:`load` time, so a broken template in a plugin nobody is generating from does not
        block every other command. A missing declaration and an unreadable file are therefore
        indistinguishable to the caller - both mean "nothing to render" - which the M5 design
        accepts because the generator reports the resulting skipped component either way.
        """
        self.load()
        plugin = self._plugins.get(technology)
        if plugin is None:
            return None
        raw_path = plugin.manifest.templates.get(target)
        if raw_path is None:
            return None
        try:
            path = plugin.manifest.resolve_path(raw_path, f"templates.{target}")
            return path.read_text(encoding="utf-8")
        except (ManifestPathEscapeError, OSError):
            return None

    # ------------------------------------------------------------------ #
    # Schema loading                                                     #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _load_schema(
        manifest: Manifest,
    ) -> tuple[Mapping[str, object] | None, PluginLoadFailure | None]:
        """Load a plugin's settings schema.

        A declared-but-unreadable schema is a failure, not an absent schema. The two would
        otherwise be indistinguishable to every consumer, so a typo in a filename would silently
        make one technology accept anything.

        Returns:
            A ``(schema, failure)`` pair. A plugin that declares no schema yields ``(None, None)``.
        """
        if manifest.settings_schema_inline is not None:
            return manifest.settings_schema_inline, None
        if manifest.settings_schema_path is None:
            return None, None
        try:
            return _read_schema_file(manifest, manifest.settings_schema_path), None
        except InvalidSettingsSchemaError as exc:
            return None, PluginLoadFailure(
                source=f"{manifest.name}:settings_schema",
                origin=PluginOrigin.FILESYSTEM,
                reason=str(exc),
                plugin_dir=manifest.plugin_dir,
            )


def _profile(plugin: RegisteredPlugin) -> TechnologyProfile:
    """Project one resolved plugin's manifest to the narrow profile the core is allowed to see."""
    return TechnologyProfile(
        technology=plugin.manifest.name,
        category=plugin.manifest.category,
        profile=plugin.manifest.profile,
    )


def _plugin_defect(component: Component, rule: str, message: str) -> Issue:
    """Report a misbehaving plugin as an issue against the component that triggered it."""
    return Issue(
        rule=rule,
        message=message,
        severity=Severity.ERROR,
        remedy=f"Report this to the maintainer of the {component.technology!r} plugin, or "
        f"remove python_module from its manifest to fall back to schema-only validation.",
        components=(component.id,),
    )


def _read_schema_file(manifest: Manifest, raw_path: str) -> Mapping[str, object]:
    """Read a plugin's path-referenced settings schema.

    Args:
        manifest: The manifest declaring the schema.
        raw_path: Its ``settings_schema`` path, exactly as written.

    Returns:
        The parsed JSON Schema.

    Raises:
        InvalidSettingsSchemaError: If the path escapes the plugin directory, the file cannot be
            read, it is not valid JSON, or it is not a JSON object.
    """
    path: Path | None = None
    try:
        # Re-confines: parse-time checking alone leaves a window for a swapped symlink.
        path = manifest.resolve_path(raw_path, "settings_schema")
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except ManifestPathEscapeError as exc:
        raise InvalidSettingsSchemaError(manifest.name, path, exc.message) from exc
    except OSError as exc:
        raise InvalidSettingsSchemaError(
            manifest.name, path, f"file could not be read ({exc})"
        ) from exc
    except json.JSONDecodeError as exc:
        raise InvalidSettingsSchemaError(
            manifest.name, path, f"file is not valid JSON ({exc})"
        ) from exc

    if not isinstance(loaded, dict):
        raise InvalidSettingsSchemaError(
            manifest.name,
            path,
            f"expected a JSON object at the top level, got {type(loaded).__name__}",
        )
    return loaded


def _warnings_for(manifest: Manifest) -> tuple[str, ...]:
    """Non-fatal notes about an otherwise usable plugin."""
    warnings: list[str] = []
    if manifest.has_unknown_profile:
        warnings.append(
            f"profile {manifest.profile_raw!r} is not a known DeploymentProfile and is treated as "
            f"no hint. Recommendations will not use it."
        )
    return tuple(warnings)


def _settings_path(path: Sequence[str | int]) -> str:
    """Render a jsonschema error path as a dotted field path, e.g. ``buckets.1``.

    Not a JSON Pointer: the audience is a form field or a YAML key, and ``buckets.1`` reads better
    there than ``/buckets/1``.
    """
    return ".".join(str(segment) for segment in path)
