"""The two rules that delegate to a plugin.

Everything else in the rule set reasons about structure the core already understands. These two
ask the plugin world instead - one for the settings schema, one for the plugin's own rules - and
so they take their port in the constructor rather than reading it from the context. The context
carries what *every* rule may look at; a dependency two rules have belongs in those two rules,
where it is visible and can be faked in a test.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.model.primitives import thaw

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.core.issues import Issue
    from dps.core.ports.component_rules import ComponentRuleProvider, RuleContext
    from dps.core.ports.settings_schema import SettingsSchemaResolver

__all__ = ["PluginContributedRules", "SettingsMatchSchema"]


class SettingsMatchSchema:
    """A component's settings must satisfy the schema its plugin declares.

    Args:
        resolver: The settings-schema port. Usually the plugin registry.
    """

    id = "settings.schema"
    description = "Component settings must satisfy their plugin's JSON Schema."

    def __init__(self, resolver: SettingsSchemaResolver) -> None:
        self._resolver = resolver

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Validate every component's settings, attributing each issue to its component."""
        for component in context.project.components:
            if context.catalog.profile_for(component.technology) is None:
                # UnknownTechnology already reports this, and a resolver asked about a technology
                # it does not know will say so too. Reporting one fact twice under two rule ids is
                # noise: on a project with no plugins installed it doubles the length of the whole
                # report.
                continue
            # thaw() because the resolver is handed plain builtins: it may pass them to a JSON
            # Schema validator, which does not know about ImmutableMapping.
            settings = thaw(component.settings)
            for issue in self._resolver.validate_settings(component.technology, settings):
                yield issue.located(component.id)


class PluginContributedRules:
    """Whatever the owning plugin itself wants to say about a component.

    The seam that lets a technology express a rule its JSON Schema cannot - typically one that
    depends on the component's neighbours. The provider is responsible for never raising; a
    misbehaving plugin comes back as an issue, not an exception.

    Args:
        provider: The component-rules port. Usually the plugin registry.
    """

    id = "plugin.rules"
    description = "Rules contributed by the plugin that owns each technology."

    def __init__(self, provider: ComponentRuleProvider) -> None:
        self._provider = provider

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Ask each component's plugin what it thinks."""
        for component in context.project.components:
            yield from self._provider.issues_for(component, context)
