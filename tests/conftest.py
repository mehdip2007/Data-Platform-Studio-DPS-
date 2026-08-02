"""Shared builders for the DPS test suite.

Exposed as fixtures rather than as an importable helper module so that pytest handles discovery
at any depth without the tests package needing to be importable.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import pytest

from dps.core.model import (
    Component,
    Connection,
    ConnectionRole,
    Environment,
    EnvironmentKind,
    Project,
    StackCategory,
)

ComponentFactory = Callable[..., Component]
ConnectionFactory = Callable[..., Connection]


@pytest.fixture
def make_component() -> ComponentFactory:
    """Return a factory for components with sensible defaults."""

    def factory(
        component_id: str = "postgres",
        technology: str = "postgres",
        category: StackCategory = StackCategory.STORAGE,
        **overrides: Any,
    ) -> Component:
        return Component(id=component_id, technology=technology, category=category, **overrides)

    return factory


@pytest.fixture
def make_connection() -> ConnectionFactory:
    """Return a factory for connections with sensible defaults."""

    def factory(
        source: str = "airflow",
        target: str = "postgres",
        role: ConnectionRole = ConnectionRole.WRITES_TO,
        **overrides: Any,
    ) -> Connection:
        return Connection(source=source, target=target, role=role, **overrides)

    return factory


@pytest.fixture
def two_component_project(
    make_component: ComponentFactory, make_connection: ConnectionFactory
) -> Project:
    """A minimal but complete project: storage, a scheduler, and an edge between them."""
    return Project(
        name="demo",
        display_name="Demo Platform",
        components=(
            make_component("postgres"),
            make_component("airflow", technology="airflow", category=StackCategory.SCHEDULING),
        ),
        connections=(make_connection(),),
        environments=(Environment(name="local", kind=EnvironmentKind.LOCAL),),
    )
