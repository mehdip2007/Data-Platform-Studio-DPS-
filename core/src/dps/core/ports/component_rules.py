"""The seam through which a plugin contributes its own validation rules.

The validation engine (M3) is a separate package that depends on ``dps-core`` and **not** on the
plugin SDK (ADR-0006). It still needs a plugin's technology-specific rules, so the core declares
the port here and the SDK's registry implements it. Both point inward; neither imports the other.

Most rules that look technology-specific are not. "Kafka without consumers" is really *a streaming
component with no inbound reader*, equally true of Kinesis and Pulsar, so it lives in the engine
keyed on :class:`~dps.core.model.enums.StackCategory`. What is left here is the genuinely
technology-specific remainder - a rule that needs to know what *this* technology means, and often
what its neighbours are. See ADR-0009.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from dps.core.ports.technology_catalog import PermissiveTechnologyCatalog

if TYPE_CHECKING:
    from dps.core.issues import Issue
    from dps.core.model.component import Component
    from dps.core.model.graph import ProjectGraph
    from dps.core.model.project import Project
    from dps.core.ports.technology_catalog import TechnologyCatalog

__all__ = ["ComponentRuleProvider", "NoComponentRules", "RuleContext", "context_for"]


@dataclass(frozen=True, slots=True)
class RuleContext:
    """Everything a rule is allowed to look at.

    A concrete type rather than a Protocol: a rule author wants a real object with real attributes,
    and every field here is already a core type, so nothing is dragged inward by carrying them.

    Passing a context instead of bare arguments is deliberate. The reserved contract in ADR-0006
    was ``validate(component)``, which would have made a plugin unable to say anything about its
    neighbours. Widening to a context - rather than to a second positional argument - means the
    *next* thing a rule needs can be added without breaking every plugin that implements the
    signature. Same reasoning that made ``get_rules()`` a factory.

    Attributes:
        project: The whole project, so a rule can inspect neighbours and connections.
        catalog: The technology catalog, for asking what layer another component sits in.
    """

    project: Project
    catalog: TechnologyCatalog

    @property
    def graph(self) -> ProjectGraph:
        """The project's derived topology - adjacency, startup order, cycles."""
        return self.project.graph


@runtime_checkable
class ComponentRuleProvider(Protocol):
    """Supplies the plugin-contributed rules for a component."""

    def issues_for(self, component: Component, context: RuleContext) -> tuple[Issue, ...]:
        """Run the owning plugin's rules against a component.

        Implementations must not raise on account of plugin code: a plugin whose rules are broken
        or throw is itself a reportable problem, and it must not take down validation of the rest
        of the project.

        Args:
            component: The component whose owning plugin should be consulted.
            context: What the rules are allowed to look at.

        Returns:
            Every issue the plugin's rules produced. Empty when the technology has no plugin, the
            plugin declares no rules, or the rules found nothing.
        """
        ...


class NoComponentRules:
    """A provider that supplies no rules at all.

    The default when no plugin registry is wired in - the counterpart of
    :class:`~dps.core.ports.settings_schema.PermissiveSettingsResolver`, and a real implementation
    for the same reason: a call site should be able to depend on the port being present rather
    than checking for ``None``.
    """

    def issues_for(
        self,
        component: Component,  # noqa: ARG002
        context: RuleContext,  # noqa: ARG002
    ) -> tuple[Issue, ...]:
        """Return no issues.

        Args:
            component: Ignored.
            context: Ignored.

        Returns:
            Always an empty tuple.
        """
        return ()


def context_for(project: Project, catalog: TechnologyCatalog | None = None) -> RuleContext:
    """Build a :class:`RuleContext`, defaulting the catalog to the permissive one.

    Args:
        project: The project being validated.
        catalog: The technology catalog, or ``None`` for one that knows no technologies.

    Returns:
        A context ready to hand to a rule.
    """
    return RuleContext(project=project, catalog=catalog or PermissiveTechnologyCatalog())
