"""The default rule set.

Rules live in modules grouped by concern - the charter's shape, minus its ``postgres.py``,
``kafka.py`` and ``spark.py``. Those would put technology names inside a technology-agnostic
engine, which ADR-0001 forbids and ADR-0008 records the deviation for. Technology-specific rules
belong in the plugin that owns the technology, and reach the engine through
:class:`~dps.validation.rules.settings.PluginContributedRules`.

Order here is the order rules run in. It has no effect on the report, which sorts itself, but it
keeps the set readable: structure first, then layers, then ports, then the plugin world.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.ports.component_rules import NoComponentRules
from dps.core.ports.settings_schema import PermissiveSettingsResolver
from dps.validation.rules.dependencies import MissingCounterpart, category_rules
from dps.validation.rules.graph import CyclicDependencies, IsolatedComponents
from dps.validation.rules.ports import HostPortConflicts
from dps.validation.rules.settings import PluginContributedRules, SettingsMatchSchema
from dps.validation.rules.technology import CategoryMismatch, UnknownTechnology

if TYPE_CHECKING:
    from dps.core.ports.component_rules import ComponentRuleProvider
    from dps.core.ports.settings_schema import SettingsSchemaResolver
    from dps.validation.rule import Rule

__all__ = [
    "CategoryMismatch",
    "CyclicDependencies",
    "HostPortConflicts",
    "IsolatedComponents",
    "MissingCounterpart",
    "PluginContributedRules",
    "SettingsMatchSchema",
    "UnknownTechnology",
    "category_rules",
    "default_rules",
]


def default_rules(
    settings: SettingsSchemaResolver | None = None,
    component_rules: ComponentRuleProvider | None = None,
) -> tuple[Rule, ...]:
    """Assemble the rules DPS runs by default.

    Args:
        settings: The settings-schema port for
            :class:`~dps.validation.rules.settings.SettingsMatchSchema`. Defaults to the permissive
            resolver, which finds nothing.
        component_rules: The component-rules port for
            :class:`~dps.validation.rules.settings.PluginContributedRules`. Defaults to supplying
            no rules.

    Returns:
        Every default rule, in run order.
    """
    return (
        CyclicDependencies(),
        IsolatedComponents(),
        *category_rules(),
        HostPortConflicts(),
        UnknownTechnology(),
        CategoryMismatch(),
        SettingsMatchSchema(settings or PermissiveSettingsResolver()),
        PluginContributedRules(component_rules or NoComponentRules()),
    )
