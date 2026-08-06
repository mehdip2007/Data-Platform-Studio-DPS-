"""Rules about network ports.

The model already guarantees port *names* are unique within a component. What it cannot see is a
collision between two components, because no component knows about the others.
"""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from dps.core.issues import Issue, Severity

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.core.ports.component_rules import RuleContext

__all__ = ["HostPortConflicts"]

#: One claimant on a host port is not a conflict.
_MIN_CLAIMANTS = 2


class HostPortConflicts:
    """Two components cannot publish the same host port."""

    id = "ports.host-conflict"
    description = "No two components may bind the same host port and protocol."

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Report each host port claimed by more than one component."""
        claims: dict[tuple[int, str], list[tuple[str, str]]] = defaultdict(list)
        for component in context.project.components:
            for port in component.ports:
                if port.host_port is not None:
                    claims[(port.host_port, port.protocol)].append((component.id, port.name))

        for (host_port, protocol), claimants in sorted(claims.items()):
            if len(claimants) < _MIN_CLAIMANTS:
                continue
            owners = ", ".join(f"{component}.{name}" for component, name in claimants)
            yield Issue(
                rule=self.id,
                message=(
                    f"host port {host_port}/{protocol} is claimed by {len(claimants)} components "
                    f"({owners}), so only the first to start will bind it and the rest will fail"
                ),
                severity=Severity.ERROR,
                remedy=(
                    "Give all but one of them a different host_port, or drop host_port entirely "
                    "where the component only needs to be reachable inside the platform."
                ),
                components=tuple(sorted({component for component, _ in claimants})),
            )
