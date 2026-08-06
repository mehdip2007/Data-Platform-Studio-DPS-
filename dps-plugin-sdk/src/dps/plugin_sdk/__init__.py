"""Data Platform Studio Plugin SDK.

Everything an author needs to write, package, and distribute a DPS plugin, and everything the CLI
and the core's ports need to discover and consume plugins.

The SDK sits one layer out from ``dps-core``. It depends on ``dps-core`` for the ports it
implements (:class:`~dps.core.ports.settings_schema.SettingsSchemaResolver`,
:class:`~dps.core.ports.technology_catalog.TechnologyCatalog`) and carries ``jsonschema`` for
settings validation - a dependency deliberately kept out of the core. See ADR-0001 and ADR-0006.
"""

from __future__ import annotations

from dps.plugin_sdk.capability import load_plugin_rules
from dps.plugin_sdk.errors import (
    CapabilityModuleError,
    DuplicatePluginError,
    IncompatiblePluginError,
    InvalidManifestError,
    InvalidSettingsSchemaError,
    ManifestPathEscapeError,
    PluginSdkError,
    StrictModeError,
    UnknownCategoryError,
)
from dps.plugin_sdk.manifest import MANIFEST_VERSION, Manifest, load_manifest
from dps.plugin_sdk.registry import RegisteredPlugin, Registry
from dps.plugin_sdk.rules import RULES_FACTORY, PluginRules
from dps.plugin_sdk.sources import (
    DiscoveredPlugin,
    DiscoveryItem,
    EntryPointSource,
    FilesystemSource,
    PluginLoadFailure,
    PluginOrigin,
    PluginSource,
)

__version__ = "0.2.0"

__all__ = [
    "MANIFEST_VERSION",
    "RULES_FACTORY",
    "CapabilityModuleError",
    "DiscoveredPlugin",
    "DiscoveryItem",
    "DuplicatePluginError",
    "EntryPointSource",
    "FilesystemSource",
    "IncompatiblePluginError",
    "InvalidManifestError",
    "InvalidSettingsSchemaError",
    "Manifest",
    "ManifestPathEscapeError",
    "PluginLoadFailure",
    "PluginOrigin",
    "PluginRules",
    "PluginSdkError",
    "PluginSource",
    "RegisteredPlugin",
    "Registry",
    "StrictModeError",
    "UnknownCategoryError",
    "__version__",
    "load_manifest",
    "load_plugin_rules",
]
