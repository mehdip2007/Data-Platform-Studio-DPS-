"""Tests for the derived topology view: adjacency, startup order and cycles."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dps.core.errors import CyclicDependencyError
from dps.core.model import (
    Component,
    Connection,
    ConnectionRole,
    Project,
    ProjectGraph,
    StackCategory,
)


def component(component_id: str) -> Component:
    return Component(id=component_id, technology=component_id, category=StackCategory.PROCESSING)


def edge(source: str, target: str) -> Connection:
    return Connection(source=source, target=target, role=ConnectionRole.DEPENDS_ON)


def graph_of(*edges: tuple[str, str], nodes: tuple[str, ...] = ()) -> ProjectGraph:
    """Build a graph directly, bypassing Project so cycles can be constructed."""
    ids = {node for pair in edges for node in pair} | set(nodes)
    return ProjectGraph(
        [component(node) for node in sorted(ids)],
        [edge(source, target) for source, target in edges],
    )


class TestAdjacency:
    def test_dependencies_and_dependents(self) -> None:
        graph = graph_of(("spark", "minio"), ("spark", "kafka"))
        assert graph.dependencies_of("spark") == ("kafka", "minio")
        assert graph.dependents_of("minio") == ("spark",)
        assert graph.dependencies_of("minio") == ()

    def test_unknown_component_has_no_neighbours(self) -> None:
        graph = graph_of(("spark", "minio"))
        assert graph.dependencies_of("nope") == ()
        assert graph.dependents_of("nope") == ()

    def test_isolated_components(self) -> None:
        graph = graph_of(("spark", "minio"), nodes=("grafana",))
        assert graph.is_isolated("grafana")
        assert not graph.is_isolated("spark")

    def test_node_ids_preserve_input_order(self) -> None:
        graph = ProjectGraph([component("b"), component("a")], [])
        assert graph.node_ids == ("b", "a")

    def test_parallel_edges_collapse_in_adjacency(self) -> None:
        graph = ProjectGraph(
            [component("a"), component("b")],
            [
                Connection(source="a", target="b", role=ConnectionRole.READS_FROM),
                Connection(source="a", target="b", role=ConnectionRole.WRITES_TO),
            ],
        )
        assert graph.dependencies_of("a") == ("b",)


class TestTopologicalOrder:
    def test_dependencies_come_first(self) -> None:
        graph = graph_of(("spark", "minio"), ("dbt", "spark"))
        assert graph.topological_order() == ("minio", "spark", "dbt")

    def test_empty_graph(self) -> None:
        assert ProjectGraph([], []).topological_order() == ()

    def test_isolated_components_are_included(self) -> None:
        graph = graph_of(("spark", "minio"), nodes=("grafana",))
        assert set(graph.topological_order()) == {"grafana", "minio", "spark"}

    def test_ties_break_alphabetically_for_byte_stable_artifacts(self) -> None:
        graph = graph_of(("z", "a"), ("z", "b"), ("z", "c"))
        assert graph.topological_order() == ("a", "b", "c", "z")

    def test_order_is_reproducible(self) -> None:
        edges = (("d", "c"), ("c", "b"), ("b", "a"), ("d", "a"))
        assert graph_of(*edges).topological_order() == graph_of(*edges).topological_order()

    def test_diamond(self) -> None:
        graph = graph_of(("top", "left"), ("top", "right"), ("left", "base"), ("right", "base"))
        order = graph.topological_order()
        assert order.index("base") < order.index("left")
        assert order.index("left") < order.index("top")


class TestCycles:
    def test_two_node_cycle_is_detected(self) -> None:
        graph = graph_of(("a", "b"), ("b", "a"))
        assert graph.has_cycle()
        with pytest.raises(CyclicDependencyError) as caught:
            graph.topological_order()
        assert set(caught.value.cycle) == {"a", "b"}

    def test_error_explains_and_names_the_cycle(self) -> None:
        graph = graph_of(("a", "b"), ("b", "c"), ("c", "a"))
        with pytest.raises(CyclicDependencyError) as caught:
            graph.topological_order()
        message = str(caught.value)
        assert "->" in message
        assert "no component in it can start first" in message

    def test_acyclic_graph_reports_no_cycle(self) -> None:
        assert not graph_of(("a", "b")).has_cycle()

    def test_cycle_returns_the_members_as_data(self) -> None:
        """A validation rule needs the cycle as a value, not as an exception to catch."""
        cycle = graph_of(("a", "b"), ("b", "a")).cycle()
        assert cycle is not None
        assert set(cycle) == {"a", "b"}

    def test_cycle_is_none_when_acyclic(self) -> None:
        assert graph_of(("a", "b"), ("b", "c")).cycle() is None

    def test_cycle_is_none_for_an_empty_graph(self) -> None:
        assert ProjectGraph([], []).cycle() is None

    def test_cycle_agrees_with_the_raised_error(self) -> None:
        graph = graph_of(("a", "b"), ("b", "c"), ("c", "a"))
        with pytest.raises(CyclicDependencyError) as caught:
            graph.topological_order()
        assert graph.cycle() == caught.value.cycle

    def test_cycle_is_found_even_with_an_acyclic_prefix(self) -> None:
        graph = graph_of(("entry", "a"), ("a", "b"), ("b", "a"))
        with pytest.raises(CyclicDependencyError) as caught:
            graph.topological_order()
        assert set(caught.value.cycle) == {"a", "b"}

    def test_self_connections_are_rejected_before_they_reach_the_graph(self) -> None:
        # SelfConnectionError is a ValueError, so Pydantic surfaces it as a ValidationError.
        with pytest.raises(ValidationError, match="cannot connect to itself"):
            Connection(source="a", target="a", role=ConnectionRole.DEPENDS_ON)


class TestProjectIntegration:
    def test_project_graph_is_derived_fresh(self, two_component_project: Project) -> None:
        first = two_component_project.graph
        second = two_component_project.graph
        assert first is not second
        assert first.node_ids == second.node_ids

    def test_graph_reflects_derivations(self, two_component_project: Project) -> None:
        assert two_component_project.graph.topological_order() == ("postgres", "airflow")
        reduced = two_component_project.without_component("postgres")
        assert reduced.graph.topological_order() == ("airflow",)
