"""Tests for the two concrete Suggestion implementations.

Each ``apply()`` must call exactly the ``Project.with_*`` method its docstring promises, and leave
the project it was handed unchanged (ADR-0003, ADR-0010).
"""

from __future__ import annotations

from dps.core.model import ConnectionRole, StackCategory
from dps.recommendation.suggestion import AddConnection, Suggestion, UpdateComponentTechnology
from tests.unit.recommendation.builders import component, edge, project_of

C = StackCategory
R = ConnectionRole


class TestAddConnection:
    def test_components_is_source_and_target(self) -> None:
        suggestion = AddConnection(
            id="s1",
            rule="test.rule",
            summary="summary",
            connection=edge("a", "b", R.WRITES_TO),
        )
        assert suggestion.components == ("a", "b")

    def test_apply_adds_the_connection(self) -> None:
        project = project_of([component("a"), component("b")])
        connection = edge("a", "b", R.WRITES_TO)
        suggestion = AddConnection(
            id="s1", rule="test.rule", summary="summary", connection=connection
        )

        updated = suggestion.apply(project)

        assert connection in updated.connections
        assert connection not in project.connections

    def test_apply_does_not_mutate_the_original_project(self) -> None:
        project = project_of([component("a"), component("b")])
        before = project.model_dump()
        suggestion = AddConnection(
            id="s1", rule="test.rule", summary="summary", connection=edge("a", "b", R.WRITES_TO)
        )

        suggestion.apply(project)

        assert project.model_dump() == before

    def test_satisfies_the_suggestion_protocol(self) -> None:
        suggestion = AddConnection(
            id="s1", rule="test.rule", summary="summary", connection=edge("a", "b")
        )
        assert isinstance(suggestion, Suggestion)


class TestUpdateComponentTechnology:
    def test_components_is_the_single_component_id(self) -> None:
        suggestion = UpdateComponentTechnology(
            id="s1", rule="test.rule", summary="summary", component_id="db", technology="postgres"
        )
        assert suggestion.components == ("db",)

    def test_apply_replaces_only_the_technology(self) -> None:
        original = component("db", C.STORAGE, technology="unknown-db", display_name="Database")
        project = project_of([original])
        suggestion = UpdateComponentTechnology(
            id="s1", rule="test.rule", summary="summary", component_id="db", technology="postgres"
        )

        updated = suggestion.apply(project)
        new_component = updated.component("db")

        assert new_component.technology == "postgres"
        assert new_component.category is C.STORAGE
        assert new_component.display_name == "Database"

    def test_apply_does_not_mutate_the_original_project(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="unknown-db")])
        before = project.model_dump()
        suggestion = UpdateComponentTechnology(
            id="s1", rule="test.rule", summary="summary", component_id="db", technology="postgres"
        )

        suggestion.apply(project)

        assert project.model_dump() == before

    def test_satisfies_the_suggestion_protocol(self) -> None:
        suggestion = UpdateComponentTechnology(
            id="s1", rule="test.rule", summary="summary", component_id="db", technology="postgres"
        )
        assert isinstance(suggestion, Suggestion)
