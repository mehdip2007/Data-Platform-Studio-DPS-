"""Shared builders for the generation tests.

A sibling module rather than an importable package, mirroring ``tests.unit.recommendation.builders``
for the same reason: the test tree has no ``__init__.py`` files that would make it one.
"""

from __future__ import annotations

from collections.abc import Iterable

from dps.core.model import Component, Connection, ConnectionRole, Project, StackCategory

__all__ = ["FakeTemplateProvider", "component", "edge", "project_of"]


class FakeTemplateProvider:
    """A provider that knows exactly the templates it is told about."""

    def __init__(self, known: dict[tuple[str, str], str] | None = None) -> None:
        self._known = known or {}

    def with_template(self, technology: str, target: str, source: str) -> FakeTemplateProvider:
        """Return a new provider with one more template registered."""
        updated = dict(self._known)
        updated[(technology, target)] = source
        return FakeTemplateProvider(updated)

    def template_for(self, technology: str, target: str) -> str | None:
        return self._known.get((technology, target))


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
