"""Error hierarchy for the DPS Plugin SDK.

Every error explains *why* something is wrong, not merely that it is - the same obligation the core
carries (see :mod:`dps.core.errors`). Errors carry structured attributes so a CLI can render them
plainly and a UI can render them richly.

Errors raised while *loading one plugin* must never abort discovery of the others. Sources catch
:class:`PluginSdkError` and convert it to a :class:`~dps.plugin_sdk.sources.PluginLoadFailure`,
which the registry collects and the CLI reports. Skipping a broken plugin is fine; skipping it
silently is not (ADR-0006).
"""

from __future__ import annotations

from pathlib import Path

__all__ = [
    "CapabilityModuleError",
    "DuplicatePluginError",
    "IncompatiblePluginError",
    "InvalidManifestError",
    "InvalidSettingsSchemaError",
    "ManifestPathEscapeError",
    "PluginSdkError",
    "StrictModeError",
    "UnknownCategoryError",
]


class PluginSdkError(Exception):
    """Base class for every error raised by the Plugin SDK."""


class InvalidManifestError(PluginSdkError, ValueError):
    """A plugin manifest is malformed or violates a manifest invariant.

    Inherits :class:`ValueError` because manifests are loaded from YAML, and a malformed document is
    a value-level failure at the boundary.
    """

    def __init__(self, plugin_dir: Path, message: str) -> None:
        self.plugin_dir = plugin_dir
        self.message = message
        super().__init__(f"Invalid manifest in {plugin_dir}: {message}")


class UnknownCategoryError(InvalidManifestError):
    """A manifest declares a ``category`` that is not a legal ``StackCategory``.

    Categories are a closed vocabulary (ADR-0003, ADR-0007): the recommendation, validation, and
    diagram engines all reason over them and cannot handle unseen values. An unknown category is
    rejected at load rather than coerced, because dropping it corrupts the model and coercing it
    lies. The remedy is a plugin upgrade - declared via ``requires_dps``, which DPS enforces - not
    loader leniency.
    """


class ManifestPathEscapeError(InvalidManifestError):
    """A path-referenced manifest field resolves outside the plugin directory.

    Every path-referenced field (``settings_schema``, ``templates.*``, and anything added later)
    must resolve inside the plugin directory. ``settings_schema: ../../../etc/passwd`` is a read
    primitive today; once templates are loaded by path it is arbitrary file contents flowing into
    generated output. The rule is field-agnostic and stated once (ADR-0006).

    Confinement is checked twice on purpose: once when the manifest is parsed, so a bad plugin
    fails fast, and again every time a path is actually resolved for reading. Checking only at
    parse time would leave a window in which a symlink swapped afterwards escapes the directory.
    """


class InvalidSettingsSchemaError(PluginSdkError):
    """A plugin declares a settings schema that cannot be read or is not a JSON Schema object.

    This is an error rather than a silently absent schema because the two are indistinguishable to
    every consumer: a plugin with no schema accepts any settings. A typo in a schema filename would
    otherwise restore the permissive behaviour that ADR-0006 replaced, for that one technology,
    with no message anywhere.
    """

    def __init__(self, plugin_name: str, path: Path | None, reason: str) -> None:
        self.plugin_name = plugin_name
        self.path = path
        self.reason = reason
        location = f" ({path})" if path is not None else ""
        super().__init__(
            f"Plugin {plugin_name!r} declares a settings schema that could not be loaded"
            f"{location}: {reason}. Settings for this technology cannot be validated, and an "
            f"unvalidatable schema is treated as an error rather than as no schema - otherwise "
            f"the plugin would silently accept anything."
        )


class IncompatiblePluginError(PluginSdkError):
    """A plugin's ``requires_dps`` floor is not satisfied by this DPS build.

    The forward-compatibility mechanism from ADR-0006: rather than loading a plugin leniently and
    failing later in a confusing place, DPS refuses it here and says which version would work.
    """

    def __init__(self, plugin_name: str, requires_dps: str, dps_version: str) -> None:
        self.plugin_name = plugin_name
        self.requires_dps = requires_dps
        self.dps_version = dps_version
        super().__init__(
            f"Plugin {plugin_name!r} requires DPS {requires_dps}, but this is DPS {dps_version}. "
            f"Upgrade DPS, or install a version of the plugin that supports {dps_version}. The "
            f"plugin is not loaded, because a plugin that declares it needs newer DPS may rely on "
            f"a category, field or behaviour this build does not have."
        )


class CapabilityModuleError(PluginSdkError):
    """A plugin's ``python_module`` could not be turned into usable rules.

    Deliberately specific about *which* of the several things went wrong - the module is missing,
    it raised on import, it defines no factory, the factory raised, or what it returned does not
    implement the Protocol. An ``AttributeError`` at call time is not a diagnosis, and the author
    who has to fix it is usually not the person who sees the message.
    """

    def __init__(self, plugin_name: str, python_module: str, reason: str) -> None:
        self.plugin_name = plugin_name
        self.python_module = python_module
        self.reason = reason
        super().__init__(
            f"Plugin {plugin_name!r} declares python_module {python_module!r}, but its rules "
            f"could not be loaded: {reason}"
        )


class StrictModeError(PluginSdkError):
    """A plugin load failure, made fatal because ``--strict-plugins`` is set.

    Wraps rather than replaces the underlying explanation: CI needs to know precisely what broke,
    and re-wording a specific failure into a generic one loses exactly that.
    """

    def __init__(self, source: str, reason: str) -> None:
        self.source = source
        self.reason = reason
        super().__init__(
            f"{reason} (from {source}). This is fatal because --strict-plugins is set; without it "
            f"the plugin would be skipped and reported."
        )


class DuplicatePluginError(PluginSdkError):
    """Two sources supply a plugin with the same name.

    Filesystem sources take precedence over entry-point sources, and earlier search paths take
    precedence over later ones (ADR-0006). Shadowing is not silent: this error is raised only in
    ``--strict-plugins`` mode (CI). Interactive use resolves to the winning entry and records the
    shadowing on the resolved plugin, so the conflict is inspectable rather than fatal.
    """

    def __init__(self, name: str, sources: tuple[str, ...]) -> None:
        self.name = name
        self.sources = sources
        super().__init__(
            f"Plugin {name!r} is supplied by multiple sources: {', '.join(sources)}. "
            f"Filesystem sources win, but in strict mode this is an error. Remove one of the "
            f"sources, or narrow the search path with --plugin-path."
        )
