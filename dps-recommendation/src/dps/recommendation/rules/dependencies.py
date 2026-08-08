"""Turn a missing counterpart into a connection to something already there.

Mirrors ``dps.validation.rules.dependencies.MissingCounterpart``: the same category-level gap -
"a streaming component with no consumer", "a warehouse with no source" - answered by proposing a
connection to an existing, otherwise-unrelated component already in a plausible category. Never by
inventing a new component: picking which technology should fill a missing layer is a judgement
call the deterministic engine has no basis for. See ADR-0010.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from dps.core.model.connection import Connection
from dps.core.model.enums import ConnectionRole, StackCategory
from dps.recommendation.suggestion import AddConnection

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.core.model.component import Component
    from dps.core.model.project import Project
    from dps.recommendation.context import RecommendationContext
    from dps.recommendation.suggestion import Suggestion

__all__ = ["ConnectExistingCounterpart", "category_rules"]


@dataclass(frozen=True, slots=True)
class ConnectExistingCounterpart:
    """Wire an existing component into one that is missing a counterpart of some role.

    One parameterised rule rather than seven near-identical classes, mirroring
    ``MissingCounterpart``'s own reasoning: the shape repeats exactly, and each instance still has
    its own stable ``id``.

    Attributes:
        id: Stable rule id.
        description: One line describing what the rule looks for and proposes.
        addresses: The validation rule id this responds to, e.g.
            ``deps.streaming-without-consumer``.
        role: The connection role a qualifying edge must have.
        inbound: True if the new edge should point *into* the flagged component (candidate is the
            source), False if it should point out of it (candidate is the target). Matches
            ``MissingCounterpart.inbound`` for the same rule.
        candidate_categories: Categories a counterpart may plausibly belong to.
    """

    id: str
    description: str
    addresses: str
    role: ConnectionRole
    inbound: bool
    candidate_categories: frozenset[StackCategory]

    def propose(self, context: RecommendationContext) -> Iterable[Suggestion]:
        """Propose connecting an existing candidate to each component the issue names."""
        for issue in context.issues_for(self.addresses):
            for component_id in issue.components:
                component = context.project.component(component_id)
                for candidate in self._candidates(context.project, component):
                    yield self._suggestion(component, candidate)

    def _suggestion(self, component: Component, candidate: Component) -> AddConnection:
        source, target = (
            (candidate.id, component.id) if self.inbound else (component.id, candidate.id)
        )
        connection = Connection(source=source, target=target, role=self.role)
        return AddConnection(
            id=f"{self.id}:{connection.source}:{connection.role.value}:{connection.target}",
            rule=self.id,
            summary=(
                f"Connect {candidate.label!r} to {component.label!r} ({self.role.value}), "
                f"addressing {self.addresses!r}."
            ),
            connection=connection,
        )

    def _candidates(self, project: Project, component: Component) -> Iterable[Component]:
        """Existing components in a plausible category with no qualifying edge yet."""
        existing_edges = (
            project.connections_to(component.id)
            if self.inbound
            else project.connections_from(component.id)
        )
        already_connected = {
            (edge.source if self.inbound else edge.target)
            for edge in existing_edges
            if edge.role is self.role
        }
        for candidate in project.components:
            if candidate.id == component.id:
                continue
            if candidate.category not in self.candidate_categories:
                continue
            if candidate.id in already_connected:
                continue
            yield candidate


def category_rules() -> tuple[ConnectExistingCounterpart, ...]:
    """The category-level connection rules, one per ``deps.*`` validation rule they respond to."""
    return (
        ConnectExistingCounterpart(
            id="recommend.connect-streaming-consumer",
            description="Wire an existing processing or transformation component to read an "
            "unread stream.",
            addresses="deps.streaming-without-consumer",
            role=ConnectionRole.READS_FROM,
            inbound=True,
            candidate_categories=frozenset(
                {StackCategory.PROCESSING, StackCategory.TRANSFORMATION}
            ),
        ),
        ConnectExistingCounterpart(
            id="recommend.connect-streaming-producer",
            description="Wire an existing component to write into a stream nothing produces to.",
            addresses="deps.streaming-without-producer",
            role=ConnectionRole.WRITES_TO,
            inbound=True,
            candidate_categories=frozenset(
                {StackCategory.PROCESSING, StackCategory.TRANSFORMATION, StackCategory.STORAGE}
            ),
        ),
        ConnectExistingCounterpart(
            id="recommend.connect-warehouse-source",
            description="Wire an existing component to load data into a warehouse with no source.",
            addresses="deps.warehouse-without-source",
            role=ConnectionRole.WRITES_TO,
            inbound=True,
            candidate_categories=frozenset(
                {StackCategory.PROCESSING, StackCategory.TRANSFORMATION}
            ),
        ),
        ConnectExistingCounterpart(
            id="recommend.connect-lakehouse-source",
            description="Wire an existing component to write tables into a lakehouse with no "
            "source.",
            addresses="deps.lakehouse-without-source",
            role=ConnectionRole.WRITES_TO,
            inbound=True,
            candidate_categories=frozenset(
                {StackCategory.PROCESSING, StackCategory.TRANSFORMATION}
            ),
        ),
        ConnectExistingCounterpart(
            id="recommend.connect-visualization-source",
            description="Wire an existing data source to a visualization tool with nothing to "
            "query.",
            addresses="deps.visualization-without-source",
            role=ConnectionRole.QUERIES,
            inbound=False,
            candidate_categories=frozenset(
                {StackCategory.WAREHOUSE, StackCategory.LAKEHOUSE, StackCategory.STORAGE}
            ),
        ),
        ConnectExistingCounterpart(
            id="recommend.connect-transformation-target",
            description="Wire a transformation tool to an existing warehouse or lakehouse to "
            "write into.",
            addresses="deps.transformation-without-target",
            role=ConnectionRole.WRITES_TO,
            inbound=False,
            candidate_categories=frozenset({StackCategory.WAREHOUSE, StackCategory.LAKEHOUSE}),
        ),
        ConnectExistingCounterpart(
            id="recommend.connect-scheduler-target",
            description="Wire an existing scheduler to orchestrate a processing or "
            "transformation component.",
            addresses="deps.scheduler-orchestrates-nothing",
            role=ConnectionRole.ORCHESTRATES,
            inbound=False,
            candidate_categories=frozenset(
                {StackCategory.PROCESSING, StackCategory.TRANSFORMATION}
            ),
        ),
    )
