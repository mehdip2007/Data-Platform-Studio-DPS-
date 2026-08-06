"""Loading a plugin's capability module.

A manifest may declare ``python_module: rules``. This module turns that string into a
:class:`~dps.plugin_sdk.rules.PluginRules` instance, or into a clear explanation of why it could
not.

**Resolution order** (ADR-0009):

1. ``<plugin_dir>/<python_module>.py``, or ``<plugin_dir>/<python_module>/__init__.py``, loaded by
   path through the manifest's existing confinement.
2. Otherwise :func:`importlib.import_module`, for a plugin keeping its rules inside an installed
   package.

Directory-first matters. Interpreting the field only as an importable dotted path would work for a
pip-installed plugin and fail for a directory dropped into ``~/.dps/plugins/``, which is not on
``sys.path`` - making code a privilege of installed plugins and quietly breaking "a plugin is a
directory". An installed plugin's payload directory *is* its plugin directory, so ``rules.py`` next
to ``plugin.yaml`` works identically either way.

**Every failure is reportable, none is fatal.** A plugin whose rules will not load is a problem
with that plugin, not a reason to stop validating the rest of the project. The messages say which
of the several things went wrong, because "AttributeError" at call time is not a diagnosis.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys
from typing import TYPE_CHECKING

from dps.plugin_sdk.errors import CapabilityModuleError
from dps.plugin_sdk.rules import RULES_FACTORY, PluginRules

if TYPE_CHECKING:
    from types import ModuleType

    from dps.plugin_sdk.manifest import Manifest

__all__ = ["load_plugin_rules"]


def load_plugin_rules(manifest: Manifest) -> PluginRules | None:
    """Load the rules a plugin's capability module provides.

    Args:
        manifest: The plugin's manifest. A manifest with no ``python_module`` yields ``None``.

    Returns:
        The plugin's rules, or ``None`` when it declares no capability module.

    Raises:
        CapabilityModuleError: If the module cannot be found, cannot be imported, does not expose
            the factory, the factory raises, or what it returns does not implement
            :class:`~dps.plugin_sdk.rules.PluginRules`. Callers convert this into a reportable
            load failure rather than letting it escape.
    """
    dotted = manifest.python_module
    if dotted is None:
        return None

    module = _import_module(manifest, dotted)
    factory = getattr(module, RULES_FACTORY, None)
    if factory is None:
        raise CapabilityModuleError(
            manifest.name,
            dotted,
            f"the module defines no {RULES_FACTORY}(). A capability module must expose "
            f"`def {RULES_FACTORY}() -> PluginRules` at module scope.",
        )
    if not callable(factory):
        raise CapabilityModuleError(
            manifest.name,
            dotted,
            f"{RULES_FACTORY} is a {type(factory).__name__}, not a function. It must be callable "
            f"and return an object implementing PluginRules.",
        )

    try:
        rules = factory()
    except Exception as exc:
        raise CapabilityModuleError(
            manifest.name,
            dotted,
            f"{RULES_FACTORY}() raised {type(exc).__name__}: {exc}",
        ) from exc

    # `isinstance` against a runtime_checkable Protocol only checks that the attribute exists,
    # not that it is callable, so `validate = 1` would slip through. Check both.
    validate = getattr(rules, "validate", None)
    if not isinstance(rules, PluginRules) or not callable(validate):
        detail = (
            "it has no `validate` method"
            if validate is None
            else f"`validate` is a {type(validate).__name__}, not a method"
        )
        raise CapabilityModuleError(
            manifest.name,
            dotted,
            f"{RULES_FACTORY}() returned a {type(rules).__name__} that does not implement "
            f"PluginRules: {detail}. The expected signature is "
            f"`validate(self, component, context) -> tuple[Issue, ...]`.",
        )
    return rules


def _import_module(manifest: Manifest, dotted: str) -> ModuleType:
    """Import the capability module, preferring one inside the plugin directory."""
    from_directory = _module_path(manifest, dotted)
    if from_directory is not None:
        return from_directory
    try:
        return importlib.import_module(dotted)
    except Exception as exc:
        relative = dotted.replace(".", "/")
        raise CapabilityModuleError(
            manifest.name,
            dotted,
            f"looked for {relative}.py and {relative}/__init__.py in the plugin directory and "
            f"found neither, and importing {dotted!r} as an installed module raised "
            f"{type(exc).__name__}: {exc}. Note that python_module names a *module*, so rules.py "
            f"on disk is written as `python_module: rules`.",
        ) from exc


def _module_path(manifest: Manifest, dotted: str) -> ModuleType | None:
    """Load ``<plugin_dir>/<dotted>.py`` or ``<plugin_dir>/<dotted>/__init__.py``, if present.

    Returns ``None`` when neither exists, so the caller can fall back to a normal import.
    """
    relative = dotted.replace(".", "/")
    try:
        base = manifest.resolve_path(relative, "python_module")
    except Exception as exc:
        raise CapabilityModuleError(manifest.name, dotted, str(exc)) from exc

    candidates = (base.with_suffix(".py"), base / "__init__.py")
    source = next((path for path in candidates if path.is_file()), None)
    if source is None:
        return None

    # Namespaced so two plugins can each ship a module called `rules` without colliding in
    # sys.modules, and so a plugin's module never shadows a real installed package.
    module_name = f"dps_plugin_capability.{manifest.name}.{dotted}"
    spec = importlib.util.spec_from_file_location(module_name, source)
    if spec is None or spec.loader is None:  # pragma: no cover - defensive
        raise CapabilityModuleError(
            manifest.name, dotted, f"Python could not build an import spec for {source}"
        )
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception as exc:
        del sys.modules[module_name]
        raise CapabilityModuleError(
            manifest.name,
            dotted,
            f"importing {source.name} raised {type(exc).__name__}: {exc}",
        ) from exc
    return module
