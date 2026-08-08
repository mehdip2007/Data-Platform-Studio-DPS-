"""Tests for RecommendationContext and its factory."""

from __future__ import annotations

import pytest

from dps.core.issues import Issue
from dps.core.ports.technology_catalog import PermissiveTechnologyCatalog
from dps.recommendation.context import RecommendationContext, context_for
from tests.unit.recommendation.builders import FakeCatalog, component, edge, project_of


class TestContextFor:
    def test_defaults_to_a_catalog_that_knows_nothing(self) -> None:
        context = context_for(project_of())
        assert isinstance(context.catalog, PermissiveTechnologyCatalog)

    def test_accepts_an_explicit_catalog(self) -> None:
        catalog = FakeCatalog()
        context = context_for(project_of(), catalog=catalog)
        assert context.catalog is catalog

    def test_carries_the_given_issues(self) -> None:
        issue = Issue(rule="a.rule", message="m")
        context = context_for(project_of(), issues=(issue,))
        assert context.issues == (issue,)


class TestRecommendationContext:
    def test_graph_reflects_the_project(self) -> None:
        project = project_of([component("a"), component("b")], [edge("a", "b")])
        context = RecommendationContext(project=project, catalog=FakeCatalog())
        assert context.graph.node_ids == ("a", "b")

    def test_is_immutable(self) -> None:
        context = context_for(project_of())
        with pytest.raises(AttributeError):
            context.project = project_of()  # type: ignore[misc]

    def test_issues_for_filters_by_rule(self) -> None:
        matching = Issue(rule="deps.streaming-without-consumer", message="m", components=("k",))
        other = Issue(rule="deps.streaming-without-producer", message="m", components=("k",))
        context = context_for(project_of(), issues=(matching, other))
        assert context.issues_for("deps.streaming-without-consumer") == (matching,)

    def test_issues_for_returns_empty_when_no_match(self) -> None:
        context = context_for(project_of())
        assert context.issues_for("no.such.rule") == ()
