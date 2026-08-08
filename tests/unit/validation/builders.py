"""Shared builders for the validation tests.

A sibling module rather than an importable package: the test tree has no ``__init__.py`` files, so
pytest puts each test file's own directory on ``sys.path`` and ``from builders import ...`` works
from any test in this folder.

Rules are checked one at a time against the smallest project that exercises them. Running the whole
default set and asserting on the total would make every test sensitive to every other rule.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable

from dps.core.issues import Issue
from dps.core.model import Component, Connection, ConnectionRole, Project, StackCategory
from dps.core.ports.component_rules import RuleContext
from dps.core.ports.technology_catalog import (
    DeploymentProfile,
    TechnologyCatalog,
    TechnologyProfile,
)
from dps.validation.rule import Rule

__all__ = [
    "Checker",
    "FakeCatalog",
    "check",
    "component",
    "edge",
    "project_of",
]

Checker = Callable[..., tuple[Issue, ...]]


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


def check(
    rule: Rule, project: Project, catalog: TechnologyCatalog | None = None
) -> tuple[Issue, ...]:
    """Run one rule against one project and return its issues."""
    context = RuleContext(project=project, catalog=catalog or FakeCatalog())
    return tuple(rule.check(context))
