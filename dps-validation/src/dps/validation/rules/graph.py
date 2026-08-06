"""Rules about the shape of the dependency graph.

These need nothing but the topology - no technologies, no settings, no plugins - which is why they
work on any project from the moment it exists.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.issues import Issue, Severity

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.core.ports.component_rules import RuleContext

__all__ = ["CyclicDependencies", "IsolatedComponents"]

#: Below this, a project is a starting point rather than a set of components that forgot to
#: talk to each other.
_MIN_COMPONENTS_FOR_ISOLATION = 2


class CyclicDependencies:
    """No component can start first if the graph has a cycle."""

    id = "graph.cycle"
    description = "Components must not depend on each other in a cycle."

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Report the cycle, naming the components in it."""
        cycle = context.graph.cycle()
        if cycle is None:
            return ()
        # The cycle repeats its first element at the end to make the loop readable; the component
        # list should not.
        members = tuple(dict.fromkeys(cycle))
        return (
            Issue(
                rule=self.id,
                message=(
                    f"these components depend on each other in a cycle: {' -> '.join(cycle)}. "
                    f"Startup order is derived from the dependency graph, so a cycle means none "
                    f"of them can start first and no artifact can be generated"
                ),
                severity=Severity.ERROR,
                remedy=(
                    "Remove one of the connections, or introduce an intermediary that both sides "
                    "depend on instead of depending on each other."
                ),
                components=members,
            ),
        )


class IsolatedComponents:
    """A component wired to nothing is usually an oversight."""

    id = "graph.isolated-component"
    description = "Every component should be connected to at least one other."

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Report each component with no connections in either direction."""
        graph = context.graph
        components = context.project.components
        if len(components) < _MIN_COMPONENTS_FOR_ISOLATION:
            return
        for component in components:
            if graph.is_isolated(component.id):
                yield Issue(
                    rule=self.id,
                    message=(
                        f"{component.id!r} is not connected to anything: nothing uses it and it "
                        f"uses nothing, so it will be generated but never take part in the "
                        f"platform"
                    ),
                    severity=Severity.WARNING,
                    remedy=(
                        f"Add a connection to or from {component.id!r}, or remove it if it is no "
                        f"longer needed."
                    ),
                    components=(component.id,),
                )
