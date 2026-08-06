"""The plugin manifest: the authors' contract.

A plugin is a directory containing a ``plugin.yaml`` manifest, plus its templates, settings
schemas, docs and examples. That is the only definition of a plugin (ADR-0006). The manifest is the
part that changes the least and costs the most to change later, because every plugin author codes
against it.

Manifest v1 fields:

    name: str             required, slug-unique across the registry
    version: str          the plugin's own version
    manifest_version: int required, ``1``
    category: str         required, must be a legal ``StackCategory`` (strict)
    profile: str          optional, ``DeploymentProfile`` value or unknown slug (open enum)
    requires_dps: str     optional, PEP 440 specifier enforced at load (e.g. ``">=0.4"``)
    settings_schema:      optional, inline mapping OR path to a .json file (path is the default)
    python_module: str    optional, RESERVED in M2 (loaded in M3)
    templates: mapping    optional, target -> path (consumed by M5)

Path confinement: every path-referenced field resolves relative to the plugin directory and is
rejected if it escapes (no absolute paths, nothing that resolves outside, no escaping symlinks).
This is one vulnerability class, stated once and field-agnostic (ADR-0006).

Confinement is enforced **twice**, on purpose. :func:`load_manifest` checks it so a bad plugin
fails fast at discovery, and :meth:`Manifest.resolve_path` checks it again every time a path is
turned into something readable. Parse-time-only checking would leave a window in which a symlink
swapped after discovery escapes the directory. The manifest therefore stores the raw strings - they
are the on-disk contract - and hands out resolved paths only through the confining accessor.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.version import InvalidVersion, Version

from dps.core import __version__ as dps_version
from dps.core.model.enums import StackCategory
from dps.core.ports.technology_catalog import DeploymentProfile
from dps.plugin_sdk.errors import (
    IncompatiblePluginError,
    InvalidManifestError,
    ManifestPathEscapeError,
    UnknownCategoryError,
)

__all__ = ["MANIFEST_VERSION", "Manifest", "load_manifest"]


#: The manifest format version this SDK understands. Adding a field is backward-compatible and does
#: not bump this; it bumps only when a field changes shape. See ADR-0006.
MANIFEST_VERSION: int = 1

#: A capability module is named the way Python names a module: dotted identifiers. Validating
#: the shape here means `python_module: ../evil` is refused as the nonsense it is, rather than
#: being mangled into a path and caught later by confinement with a confusing message.
_MODULE_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")


@dataclass(frozen=True, slots=True)
class Manifest:
    """The parsed, validated contents of a plugin's ``plugin.yaml``.

    This is the SDK's in-memory representation of a plugin's metadata. The core never sees it: the
    registry projects it to a :class:`~dps.core.ports.technology_catalog.TechnologyProfile` for
    core's consumption (ADR-0006).

    Attributes:
        name: The plugin identifier. Also the value ``Component.technology`` carries.
        version: The plugin's own version string.
        manifest_version: The manifest format version (currently ``1``).
        category: The stack layer this technology belongs to.
        profile: An optional deployment hint, or ``None`` when absent or unrecognised.
        profile_raw: The ``profile`` string exactly as written. Retained even when it does not
            match a known :class:`DeploymentProfile`, so the registry can report the unknown slug
            instead of discarding it - the open enum in ADR-0006 depends on being able to see the
            fragmentation it permits.
        requires_dps: Optional PEP 440 specifier. ``None`` means no constraint. Enforced at load.
        settings_schema_path: Optional path to a JSON Schema file, as written in the manifest.
            Resolve it with :meth:`resolve_path`; do not join it yourself.
        settings_schema_inline: Optional inline JSON Schema mapping.
        python_module: Optional dotted path to a capability module. Reserved in M2 (ADR-0006).
        templates: Mapping of target name (e.g. ``docker-compose``) to template path, as written.
        plugin_dir: The directory the manifest was loaded from. Not part of the on-disk format;
            carried so path-referenced fields can be resolved later.
    """

    name: str
    version: str
    manifest_version: int
    category: StackCategory
    plugin_dir: Path
    profile: DeploymentProfile | None = None
    profile_raw: str | None = None
    requires_dps: str | None = None
    settings_schema_path: str | None = None
    settings_schema_inline: Mapping[str, object] | None = None
    python_module: str | None = None
    templates: Mapping[str, str] = field(default_factory=dict)

    @property
    def has_settings_schema(self) -> bool:
        """Whether this manifest declares a settings schema at all."""
        return self.settings_schema_path is not None or self.settings_schema_inline is not None

    @property
    def has_unknown_profile(self) -> bool:
        """Whether ``profile`` was written but is not a known :class:`DeploymentProfile`."""
        return self.profile is None and self.profile_raw is not None

    def resolve_path(self, raw: str, field_name: str) -> Path:
        """Resolve a manifest-relative path, re-checking confinement.

        The only supported way to turn a path-referenced manifest field into something readable.
        Callers must not join paths themselves: confinement checked at parse time and then bypassed
        at read time is confinement that is not enforced where it matters.

        Args:
            raw: The path as written in the manifest.
            field_name: The manifest field being resolved, for the error message.

        Returns:
            The resolved, confined absolute path.

        Raises:
            ManifestPathEscapeError: If the path is absolute or resolves outside the plugin
                directory - including via a symlink created after the manifest was parsed.
        """
        return _confine(raw, self.plugin_dir, field_name)


def load_manifest(plugin_dir: Path) -> Manifest:
    """Load and validate the ``plugin.yaml`` manifest from a plugin directory.

    Args:
        plugin_dir: The directory containing ``plugin.yaml``.

    Returns:
        The parsed :class:`Manifest`.

    Raises:
        InvalidManifestError: If ``plugin.yaml`` is missing, unparseable, missing required fields,
            or carries an unsupported ``manifest_version``.
        UnknownCategoryError: If ``category`` is not a legal :class:`StackCategory`.
        ManifestPathEscapeError: If a path-referenced field resolves outside the plugin directory.
        IncompatiblePluginError: If ``requires_dps`` is not satisfied by this DPS build.
    """
    manifest_path = plugin_dir / "plugin.yaml"
    if not manifest_path.is_file():
        raise InvalidManifestError(plugin_dir, "plugin.yaml is missing")

    try:
        raw = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise InvalidManifestError(plugin_dir, f"plugin.yaml is not valid YAML: {exc}") from exc
    except OSError as exc:
        raise InvalidManifestError(plugin_dir, f"plugin.yaml could not be read: {exc}") from exc

    if not isinstance(raw, Mapping):
        raise InvalidManifestError(
            plugin_dir, "plugin.yaml must contain a mapping at the top level"
        )

    # --- required fields ---------------------------------------------------
    name = _require_str(raw, "name", plugin_dir)
    version = _require_str(raw, "version", plugin_dir)
    manifest_version = _require_int(raw, "manifest_version", plugin_dir)
    if manifest_version != MANIFEST_VERSION:
        raise InvalidManifestError(
            plugin_dir,
            f"unsupported manifest_version {manifest_version}; this DPS supports "
            f"only {MANIFEST_VERSION}. The plugin may target a newer or older DPS - check "
            f"its requires_dps field.",
        )

    category_raw = _require_str(raw, "category", plugin_dir)
    try:
        category = StackCategory(category_raw)
    except ValueError as exc:
        raise UnknownCategoryError(
            plugin_dir,
            f"category {category_raw!r} is not a legal StackCategory. Categories are a closed "
            f"vocabulary (ADR-0003); declare requires_dps if the plugin targets a newer DPS.",
        ) from exc

    # --- optional fields ---------------------------------------------------
    profile, profile_raw = _parse_profile(raw.get("profile"), plugin_dir)
    requires_dps = _optional_str(raw.get("requires_dps"), "requires_dps", plugin_dir)
    python_module = _parse_python_module(raw.get("python_module"), plugin_dir)
    templates = _parse_templates(raw.get("templates"), plugin_dir)
    settings_schema_path, settings_schema_inline = _parse_settings_schema(
        raw.get("settings_schema"), plugin_dir
    )

    # Enforced last, so a manifest that is *also* malformed reports the malformation first: an
    # author on the wrong DPS version still deserves to hear about their typo.
    _check_requires_dps(name, requires_dps, plugin_dir)

    return Manifest(
        name=name,
        version=version,
        manifest_version=manifest_version,
        category=category,
        plugin_dir=plugin_dir,
        profile=profile,
        profile_raw=profile_raw,
        requires_dps=requires_dps,
        settings_schema_path=settings_schema_path,
        settings_schema_inline=settings_schema_inline,
        python_module=python_module,
        templates=templates,
    )


# --------------------------------------------------------------------------- #
# Parsing helpers                                                             #
# --------------------------------------------------------------------------- #


def _require_str(data: Mapping[str, object], field_name: str, plugin_dir: Path) -> str:
    value = data.get(field_name)
    if not isinstance(value, str) or not value.strip():
        raise InvalidManifestError(
            plugin_dir, f"field {field_name!r} is required and must be a string"
        )
    return value.strip()


def _require_int(data: Mapping[str, object], field_name: str, plugin_dir: Path) -> int:
    value = data.get(field_name)
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidManifestError(
            plugin_dir, f"field {field_name!r} is required and must be an integer"
        )
    return value


def _optional_str(value: object, field_name: str, plugin_dir: Path) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InvalidManifestError(
            plugin_dir, f"field {field_name!r} must be a non-empty string if present"
        )
    return value.strip()


def _check_requires_dps(name: str, requires_dps: str | None, plugin_dir: Path) -> None:
    """Enforce the ``requires_dps`` floor against this DPS build.

    Raises:
        InvalidManifestError: If the specifier is not valid PEP 440.
        IncompatiblePluginError: If this DPS version does not satisfy it.
    """
    if requires_dps is None:
        return
    try:
        specifier = SpecifierSet(requires_dps)
    except InvalidSpecifier as exc:
        raise InvalidManifestError(
            plugin_dir,
            f"field 'requires_dps' is not a valid PEP 440 specifier: {requires_dps!r}. "
            f"Write it the way a dependency is written, e.g. '>=0.4' or '>=0.4,<1.0'.",
        ) from exc
    try:
        current = Version(dps_version)
    except InvalidVersion:  # pragma: no cover - dps_version is ours and is always valid
        return
    if not specifier.contains(current, prereleases=True):
        raise IncompatiblePluginError(name, requires_dps, dps_version)


def _parse_python_module(value: object, plugin_dir: Path) -> str | None:
    """Parse ``python_module``, requiring a dotted Python module name."""
    dotted = _optional_str(value, "python_module", plugin_dir)
    if dotted is None:
        return None
    if not _MODULE_NAME.match(dotted):
        raise InvalidManifestError(
            plugin_dir,
            f"field 'python_module' must be a dotted Python module name, got {dotted!r}. It "
            f"names a module inside the plugin directory (e.g. 'rules' for rules.py), or an "
            f"installed one.",
        )
    return dotted


def _parse_profile(value: object, plugin_dir: Path) -> tuple[DeploymentProfile | None, str | None]:
    """Parse the open-enum ``profile`` field.

    Known members become a :class:`DeploymentProfile`. An unknown slug is *kept* as ``profile_raw``
    and treated as no-hint, so the registry can report it. Discarding it here would make the
    ``dps plugins lint`` reporting that ADR-0006 relies on impossible to build.

    Returns:
        A ``(known_member_or_none, raw_string_or_none)`` pair.
    """
    if value is None:
        return None, None
    if not isinstance(value, str) or not value.strip():
        raise InvalidManifestError(
            plugin_dir, "field 'profile' must be a non-empty string if present"
        )
    raw = value.strip()
    try:
        return DeploymentProfile(raw), raw
    except ValueError:
        return None, raw


def _parse_templates(value: object, plugin_dir: Path) -> Mapping[str, str]:
    if value is None:
        return {}
    if not isinstance(value, Mapping):
        raise InvalidManifestError(
            plugin_dir, "field 'templates' must be a mapping of target -> path"
        )
    templates: dict[str, str] = {}
    for key, path_value in value.items():
        if not isinstance(key, str) or not isinstance(path_value, str):
            raise InvalidManifestError(plugin_dir, "field 'templates' must map strings to strings")
        _confine(path_value, plugin_dir, f"templates.{key}")
        templates[key] = path_value
    return templates


def _parse_settings_schema(
    value: object, plugin_dir: Path
) -> tuple[str | None, Mapping[str, object] | None]:
    """Parse ``settings_schema``: accept inline mapping OR path string (path is the default)."""
    if value is None:
        return None, None
    if isinstance(value, str):
        _confine(value, plugin_dir, "settings_schema")
        return value, None
    if isinstance(value, Mapping):
        return None, dict(value)
    raise InvalidManifestError(
        plugin_dir,
        "field 'settings_schema' must be a path string or an inline mapping, "
        f"got {type(value).__name__}",
    )


def _confine(path_str: str, plugin_dir: Path, field_name: str) -> Path:
    """Resolve ``path_str`` relative to ``plugin_dir`` and reject anything that escapes.

    Args:
        path_str: The path as written in the manifest.
        plugin_dir: The plugin's root directory.
        field_name: The manifest field being confined (for the error message).

    Returns:
        The resolved, confined path.

    Raises:
        ManifestPathEscapeError: If the path is absolute, or resolves outside the plugin
            directory - whether by ``..`` or through a symlink.
    """
    path = Path(path_str)
    if path.is_absolute():
        raise ManifestPathEscapeError(
            plugin_dir, f"{field_name!r} must be relative, got absolute path {path_str!r}"
        )
    resolved = (plugin_dir / path).resolve()
    try:
        resolved.relative_to(plugin_dir.resolve())
    except ValueError as exc:
        raise ManifestPathEscapeError(
            plugin_dir, f"{field_name!r} resolves outside the plugin directory: {path_str!r}"
        ) from exc
    return resolved
