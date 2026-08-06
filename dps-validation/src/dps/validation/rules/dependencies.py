"""Rules about what each layer of the platform needs from the others.

The charter's validation examples - "Kafka without consumers", "warehouse without storage",
"Superset without a SQL endpoint" - live here, and none of them mentions a technology. "Kafka
without consumers" is really *a streaming component with no inbound reader*, equally true of
Kinesis and Pulsar. Keying these on :class:`~dps.core.model.enums.StackCategory` rather than on
technology is what lets them work before any plugin exists, and keeps the engine free of the
technology names ADR-0001 forbids in the inner layers.

All warnings. An architecture mid-design is legitimately incomplete, and an engine that errors on
every unfinished edge is one people learn to route around.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from dps.core.issues import Issue, Severity
from dps.core.model.enums import ConnectionRole, StackCategory

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable

    from dps.core.model.component import Component
    from dps.core.model.project import Project
    from dps.core.ports.component_rules import RuleContext

__all__ = ["MissingCounterpart", "category_rules"]


@dataclass(frozen=True, slots=True)
class MissingCounterpart:
    """A component of one category needs an edge of some role, and has none.

    One parameterised rule rather than six near-identical classes: the shape of "a component in
    this layer with no such connection" repeats exactly, and six copies of it would be six places
    to fix a bug in. Each instance still has its own stable ``id``, so a user filters and suppresses
    them individually.

    Attributes:
        id: Stable rule id.
        description: One line describing what is looked for.
        category: The category this applies to.
        roles: The connection roles that would satisfy it.
        inbound: True to look at edges *into* the component (something uses it), False for edges
            out of it (it uses something).
        what: Noun phrase for the missing thing, e.g. ``"consumer"``.
        why: Why its absence matters, completing the sentence "..., so <why>".
        remedy: What to do about it.
    """

    id: str
    description: str
    category: StackCategory
    roles: frozenset[ConnectionRole]
    inbound: bool
    what: str
    why: str
    remedy: str

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Report every component of this category that lacks a qualifying connection."""
        for component in context.project.components_in(self.category):
            if not self._counterparts(context.project, component):
                yield Issue(
                    rule=self.id,
                    message=(
                        f"{component.id!r} is a {self.category} component with no {self.what}, "
                        f"so {self.why}"
                    ),
                    severity=Severity.WARNING,
                    remedy=self.remedy,
                    components=(component.id,),
                )

    def _counterparts(self, project: Project, component: Component) -> Collection[str]:
        connections = (
            project.connections_to(component.id)
            if self.inbound
            else project.connections_from(component.id)
        )
        return [c.source if self.inbound else c.target for c in connections if c.role in self.roles]


def category_rules() -> tuple[MissingCounterpart, ...]:
    """The category-level dependency rules, in report-friendly order."""
    return (
        MissingCounterpart(
            id="deps.streaming-without-consumer",
            description="A streaming component should have something reading from it.",
            category=StackCategory.STREAMING,
            roles=frozenset({ConnectionRole.READS_FROM}),
            inbound=True,
            what="consumer",
            why="the events it carries are never read and the data goes nowhere",
            remedy="Add a component that reads-from it, or remove it if nothing needs it.",
        ),
        MissingCounterpart(
            id="deps.streaming-without-producer",
            description="A streaming component should have something writing to it.",
            category=StackCategory.STREAMING,
            roles=frozenset({ConnectionRole.WRITES_TO}),
            inbound=True,
            what="producer",
            why="nothing puts events into it and it will always be empty",
            remedy="Add a component that writes-to it, or model the external producer explicitly.",
        ),
        MissingCounterpart(
            id="deps.warehouse-without-source",
            description="A warehouse should have data arriving from somewhere.",
            category=StackCategory.WAREHOUSE,
            roles=frozenset({ConnectionRole.WRITES_TO}),
            inbound=True,
            what="source of data",
            why="nothing loads into it and every query will find it empty",
            remedy=(
                "Add a transformation or processing component that writes-to it, or connect it "
                "to the storage layer it should read from."
            ),
        ),
        MissingCounterpart(
            id="deps.lakehouse-without-source",
            description="A lakehouse should have data arriving from somewhere.",
            category=StackCategory.LAKEHOUSE,
            roles=frozenset({ConnectionRole.WRITES_TO}),
            inbound=True,
            what="source of data",
            why="nothing writes tables into it",
            remedy="Add a processing or transformation component that writes-to it.",
        ),
        MissingCounterpart(
            id="deps.visualization-without-source",
            description="A visualization tool needs something to query.",
            category=StackCategory.VISUALIZATION,
            roles=frozenset({ConnectionRole.QUERIES, ConnectionRole.READS_FROM}),
            inbound=False,
            what="data source to query",
            why="it will start with no data to show",
            remedy=(
                "Connect it to a warehouse, lakehouse or storage component with a queries or "
                "reads-from connection."
            ),
        ),
        MissingCounterpart(
            id="deps.transformation-without-target",
            description="A transformation tool needs somewhere to write its output.",
            category=StackCategory.TRANSFORMATION,
            roles=frozenset({ConnectionRole.WRITES_TO}),
            inbound=False,
            what="target to write to",
            why="its models are computed and then discarded",
            remedy="Connect it to the warehouse or lakehouse its models should materialise into.",
        ),
        MissingCounterpart(
            id="deps.scheduler-orchestrates-nothing",
            description="A scheduler with nothing to orchestrate has no work to do.",
            category=StackCategory.SCHEDULING,
            roles=frozenset({ConnectionRole.ORCHESTRATES}),
            inbound=False,
            what="component to orchestrate",
            why="it will run with an empty schedule",
            remedy=(
                "Add orchestrates connections to the processing or transformation components it "
                "should run."
            ),
        ),
    )
