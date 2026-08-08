"""Tests for ``ConnectExistingCounterpart``, the connection-proposal counterpart to
``dps.validation.rules.dependencies.MissingCounterpart``.
"""

from __future__ import annotations

import pytest

from dps.core.issues import Issue
from dps.core.model import ConnectionRole, StackCategory
from dps.recommendation.rules.dependencies import ConnectExistingCounterpart, category_rules
from dps.recommendation.suggestion import AddConnection
from tests.unit.recommendation.builders import component, edge, project_of, propose

C = StackCategory
R = ConnectionRole

RULES = {rule.id: rule for rule in category_rules()}


def rule(rule_id: str) -> ConnectExistingCounterpart:
    return RULES[rule_id]


def issue_for(rule_id: str, *components: str) -> Issue:
    return Issue(rule=rule_id, message="m", components=components)


class TestTheRuleSetItself:
    def test_every_rule_has_a_namespaced_id_and_a_description(self) -> None:
        for candidate in category_rules():
            assert candidate.id.startswith("recommend.")
            assert candidate.description.endswith(".")

    def test_ids_are_unique(self) -> None:
        ids = [candidate.id for candidate in category_rules()]
        assert len(ids) == len(set(ids))

    def test_one_rule_per_validation_dependency_rule(self) -> None:
        addressed = {candidate.addresses for candidate in category_rules()}
        assert addressed == {
            "deps.streaming-without-consumer",
            "deps.streaming-without-producer",
            "deps.warehouse-without-source",
            "deps.lakehouse-without-source",
            "deps.visualization-without-source",
            "deps.transformation-without-target",
            "deps.scheduler-orchestrates-nothing",
        }

    def test_a_rule_proposes_nothing_when_the_issue_it_addresses_is_absent(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("spark", C.PROCESSING)])
        for candidate in category_rules():
            assert propose(candidate, project, issues=()) == ()

    def test_a_rule_ignores_issues_from_other_rules(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("spark", C.PROCESSING)])
        unrelated = issue_for("deps.warehouse-without-source", "kafka")
        assert propose(rule("recommend.connect-streaming-consumer"), project, [unrelated]) == ()


class TestStreamingConsumer:
    """recommend.connect-streaming-consumer: a candidate READS_FROM the streaming component."""

    def test_proposes_a_processing_candidate(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("spark", C.PROCESSING)])
        (suggestion,) = propose(
            rule("recommend.connect-streaming-consumer"),
            project,
            [issue_for("deps.streaming-without-consumer", "kafka")],
        )
        assert isinstance(suggestion, AddConnection)
        assert suggestion.connection.source == "spark"
        assert suggestion.connection.target == "kafka"
        assert suggestion.connection.role is R.READS_FROM
        assert suggestion.rule == "recommend.connect-streaming-consumer"

    def test_a_candidate_outside_the_category_is_not_proposed(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("db", C.STORAGE)])
        assert (
            propose(
                rule("recommend.connect-streaming-consumer"),
                project,
                [issue_for("deps.streaming-without-consumer", "kafka")],
            )
            == ()
        )

    def test_an_already_connected_candidate_is_not_proposed_again(self) -> None:
        project = project_of(
            [component("kafka", C.STREAMING), component("spark", C.PROCESSING)],
            [edge("spark", "kafka", R.READS_FROM)],
        )
        assert (
            propose(
                rule("recommend.connect-streaming-consumer"),
                project,
                [issue_for("deps.streaming-without-consumer", "kafka")],
            )
            == ()
        )

    def test_the_flagged_component_is_never_its_own_candidate(self) -> None:
        """A rule whose candidate category happens to include the subject's own category."""
        same_category_rule = ConnectExistingCounterpart(
            id="test.self-loop",
            description="Test rule.",
            addresses="test.subject-alone",
            role=R.DEPENDS_ON,
            inbound=True,
            candidate_categories=frozenset({C.PROCESSING}),
        )
        project = project_of([component("solo", C.PROCESSING)])
        assert propose(same_category_rule, project, [issue_for("test.subject-alone", "solo")]) == ()

    def test_suggestion_id_is_stable_and_descriptive(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("spark", C.PROCESSING)])
        (suggestion,) = propose(
            rule("recommend.connect-streaming-consumer"),
            project,
            [issue_for("deps.streaming-without-consumer", "kafka")],
        )
        assert suggestion.id == "recommend.connect-streaming-consumer:spark:reads-from:kafka"

    def test_summary_names_both_components_and_the_addressed_issue(self) -> None:
        project = project_of(
            [
                component("kafka", C.STREAMING, display_name="Event Bus"),
                component("spark", C.PROCESSING, display_name="Stream Processing"),
            ]
        )
        (suggestion,) = propose(
            rule("recommend.connect-streaming-consumer"),
            project,
            [issue_for("deps.streaming-without-consumer", "kafka")],
        )
        assert "'Stream Processing'" in suggestion.summary
        assert "'Event Bus'" in suggestion.summary
        assert "deps.streaming-without-consumer" in suggestion.summary


class TestStreamingProducer:
    def test_proposes_a_candidate_that_writes_in(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("app", C.PROCESSING)])
        (suggestion,) = propose(
            rule("recommend.connect-streaming-producer"),
            project,
            [issue_for("deps.streaming-without-producer", "kafka")],
        )
        assert isinstance(suggestion, AddConnection)
        assert suggestion.connection.source == "app"
        assert suggestion.connection.target == "kafka"
        assert suggestion.connection.role is R.WRITES_TO

    def test_storage_is_an_eligible_candidate(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("cdc", C.STORAGE)])
        (suggestion,) = propose(
            rule("recommend.connect-streaming-producer"),
            project,
            [issue_for("deps.streaming-without-producer", "kafka")],
        )
        assert isinstance(suggestion, AddConnection)
        assert suggestion.connection.source == "cdc"


@pytest.mark.parametrize(
    ("rule_id", "subject_category", "candidate_category", "role", "expect_candidate_as_source"),
    [
        ("recommend.connect-warehouse-source", C.WAREHOUSE, C.PROCESSING, R.WRITES_TO, True),
        ("recommend.connect-lakehouse-source", C.LAKEHOUSE, C.TRANSFORMATION, R.WRITES_TO, True),
        ("recommend.connect-visualization-source", C.VISUALIZATION, C.WAREHOUSE, R.QUERIES, False),
        (
            "recommend.connect-transformation-target",
            C.TRANSFORMATION,
            C.WAREHOUSE,
            R.WRITES_TO,
            False,
        ),
        (
            "recommend.connect-scheduler-target",
            C.SCHEDULING,
            C.PROCESSING,
            R.ORCHESTRATES,
            False,
        ),
    ],
)
class TestEachLayerConnectsToAnExistingCandidate:
    def test_direction_matches_the_rule(
        self,
        rule_id: str,
        subject_category: StackCategory,
        candidate_category: StackCategory,
        role: ConnectionRole,
        expect_candidate_as_source: bool,
    ) -> None:
        addresses = rule(rule_id).addresses
        project = project_of(
            [component("subject", subject_category), component("candidate", candidate_category)]
        )
        (suggestion,) = propose(rule(rule_id), project, [issue_for(addresses, "subject")])
        assert isinstance(suggestion, AddConnection)
        assert suggestion.connection.role is role
        if expect_candidate_as_source:
            assert suggestion.connection.source == "candidate"
            assert suggestion.connection.target == "subject"
        else:
            assert suggestion.connection.source == "subject"
            assert suggestion.connection.target == "candidate"

    def test_no_eligible_candidate_proposes_nothing(
        self,
        rule_id: str,
        subject_category: StackCategory,
        candidate_category: StackCategory,  # noqa: ARG002 - shared parametrisation
        role: ConnectionRole,  # noqa: ARG002 - shared parametrisation
        expect_candidate_as_source: bool,  # noqa: ARG002 - shared parametrisation
    ) -> None:
        addresses = rule(rule_id).addresses
        project = project_of([component("subject", subject_category)])
        assert propose(rule(rule_id), project, [issue_for(addresses, "subject")]) == ()


class TestSeveralIssues:
    def test_each_flagged_component_gets_its_own_suggestions(self) -> None:
        project = project_of(
            [
                component("k1", C.STREAMING),
                component("k2", C.STREAMING),
                component("spark", C.PROCESSING),
            ]
        )
        suggestions = propose(
            rule("recommend.connect-streaming-consumer"),
            project,
            [
                issue_for("deps.streaming-without-consumer", "k1"),
                issue_for("deps.streaming-without-consumer", "k2"),
            ],
        )
        assert all(isinstance(s, AddConnection) for s in suggestions)
        assert {s.connection.target for s in suggestions if isinstance(s, AddConnection)} == {
            "k1",
            "k2",
        }

    def test_several_candidates_each_get_a_suggestion(self) -> None:
        project = project_of(
            [
                component("kafka", C.STREAMING),
                component("spark", C.PROCESSING),
                component("flink", C.PROCESSING),
            ]
        )
        suggestions = propose(
            rule("recommend.connect-streaming-consumer"),
            project,
            [issue_for("deps.streaming-without-consumer", "kafka")],
        )
        assert all(isinstance(s, AddConnection) for s in suggestions)
        assert {s.connection.source for s in suggestions if isinstance(s, AddConnection)} == {
            "spark",
            "flink",
        }
