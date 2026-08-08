"""Shared builders for the recommendation tests.

A sibling module rather than an importable package, mirroring ``tests.unit.validation.builders``
for the same reason: the test tree has no ``__init__.py`` files that would make it one, so pytest
puts each test file's own directory on ``sys.path``.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from dps.core.issues import Issue
from dps.core.model import Component, Connection, ConnectionRole, Project, StackCategory
from dps.core.ports.technology_catalog import (
    DeploymentProfile,
    TechnologyCatalog,
    TechnologyProfile,
)
from dps.recommendation.context import RecommendationContext
from dps.recommendation.rule import RecommendationRule
from dps.recommendation.suggestion import Suggestion

__all__ = [
    "FakeCatalog",
    "Propose",
    "component",
    "edge",
    "project_of",
    "propose",
]

Propose = Callable[..., tuple[Suggestion, ...]]


class FakeCatalog:
    """A catalog that knows exactly the technologies it is told about."""

    def __init__(self, known: dict[str, TechnologyProfile] | None = None) -> None:
        self._known = known or {}

    @classmethod
    def of(cls, **categories: StackCategory) -> FakeCatalog:
        """Build a catalog from ``technology=category`` pairs."""
        return cls(
            {
                technology: TechnologyProfile(
                    technology=technology, category=category, profile=DeploymentProfile.OLTP
                )
                for technology, category in categories.items()
            }
        )

    def profile_for(self, technology: str) -> TechnologyProfile | None:
        return self._known.get(technology)

    def technologies_in(self, category: StackCategory) -> tuple[TechnologyProfile, ...]:
        return tuple(profile for profile in self._known.values() if profile.category == category)


def component(
    component_id: str,
    category: StackCategory = StackCategory.PROCESSING,
    technology: str | None = None,
    **overrides: object,
) -> Component:
    """A component whose technology defaults to its id."""
    return Component(
        id=component_id,
        technology=technology or component_id,
        category=category,
        **overrides,  # type: ignore[arg-type]
    )


def edge(source: str, target: str, role: ConnectionRole = ConnectionRole.DEPENDS_ON) -> Connection:
    """A connection between two components."""
    return Connection(source=source, target=target, role=role)


def project_of(
    components: Iterable[Component] = (), connections: Iterable[Connection] = ()
) -> Project:
    """A project from components and connections."""
    return Project(name="demo", components=tuple(components), connections=tuple(connections))


def propose(
    rule: RecommendationRule,
    project: Project,
    issues: Iterable[Issue] = (),
    catalog: TechnologyCatalog | None = None,
) -> tuple[Suggestion, ...]:
    """Run one rule against one project and return its suggestions."""
    context = RecommendationContext(
        project=project, catalog=catalog or FakeCatalog(), issues=tuple(issues)
    )
    return tuple(rule.propose(context))
