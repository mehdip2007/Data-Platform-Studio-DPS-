"""Tests for the category-level dependency rules.

These are the charter's validation examples - "Kafka without consumers", "warehouse without
storage", "Superset without a SQL endpoint" - expressed against StackCategory rather than against
technology names, so they work on any project and before any plugin exists.
"""

from __future__ import annotations

import pytest

from dps.core.issues import Severity
from dps.core.model import ConnectionRole, StackCategory
from dps.validation.rules.dependencies import MissingCounterpart, category_rules
from tests.unit.validation.builders import check, component, edge, project_of

C = StackCategory
R = ConnectionRole

RULES = {rule.id: rule for rule in category_rules()}


def rule(rule_id: str) -> MissingCounterpart:
    return RULES[rule_id]


class TestTheRuleSetItself:
    def test_every_rule_has_a_namespaced_id_and_a_description(self) -> None:
        for candidate in category_rules():
            assert candidate.id.startswith("deps.")
            assert candidate.description.endswith(".")

    def test_ids_are_unique(self) -> None:
        ids = [candidate.id for candidate in category_rules()]
        assert len(ids) == len(set(ids))

    def test_they_are_all_warnings(self) -> None:
        """An architecture mid-design is incomplete, not invalid."""
        project = project_of([component("k", C.STREAMING)])
        for candidate in category_rules():
            for issue in check(candidate, project):
                assert issue.severity is Severity.WARNING

    def test_every_rule_offers_a_remedy(self) -> None:
        project = project_of(
            [
                component("k", C.STREAMING),
                component("w", C.WAREHOUSE),
                component("l", C.LAKEHOUSE),
                component("v", C.VISUALIZATION),
                component("t", C.TRANSFORMATION),
                component("s", C.SCHEDULING),
            ]
        )
        for candidate in category_rules():
            for issue in check(candidate, project):
                assert issue.remedy, f"{candidate.id} has no remedy"

    def test_a_component_in_another_category_is_ignored(self) -> None:
        project = project_of([component("db", C.STORAGE)])
        for candidate in category_rules():
            assert check(candidate, project) == ()


class TestStreaming:
    """The charter's headline example, keyed on the category rather than on Kafka."""

    def test_no_consumer_is_reported(self) -> None:
        project = project_of(
            [component("kafka", C.STREAMING), component("app", C.PROCESSING)],
            [edge("app", "kafka", R.WRITES_TO)],
        )
        (issue,) = check(rule("deps.streaming-without-consumer"), project)
        assert issue.components == ("kafka",)
        assert "the events it carries are never read" in issue.message

    def test_a_consumer_satisfies_it(self) -> None:
        project = project_of(
            [component("kafka", C.STREAMING), component("spark", C.PROCESSING)],
            [edge("spark", "kafka", R.READS_FROM)],
        )
        assert check(rule("deps.streaming-without-consumer"), project) == ()

    def test_no_producer_is_reported(self) -> None:
        project = project_of(
            [component("kafka", C.STREAMING), component("spark", C.PROCESSING)],
            [edge("spark", "kafka", R.READS_FROM)],
        )
        (issue,) = check(rule("deps.streaming-without-producer"), project)
        assert "always be empty" in issue.message

    def test_a_producer_satisfies_it(self) -> None:
        project = project_of(
            [component("kafka", C.STREAMING), component("app", C.PROCESSING)],
            [edge("app", "kafka", R.WRITES_TO)],
        )
        assert check(rule("deps.streaming-without-producer"), project) == ()

    def test_the_wrong_direction_does_not_count(self) -> None:
        """Kafka reading from something is not the same as something reading from Kafka."""
        project = project_of(
            [component("kafka", C.STREAMING), component("other", C.PROCESSING)],
            [edge("kafka", "other", R.READS_FROM)],
        )
        assert check(rule("deps.streaming-without-consumer"), project)


@pytest.mark.parametrize(
    ("rule_id", "category", "role", "inbound"),
    [
        ("deps.warehouse-without-source", C.WAREHOUSE, R.WRITES_TO, True),
        ("deps.lakehouse-without-source", C.LAKEHOUSE, R.WRITES_TO, True),
        ("deps.visualization-without-source", C.VISUALIZATION, R.QUERIES, False),
        ("deps.transformation-without-target", C.TRANSFORMATION, R.WRITES_TO, False),
        ("deps.scheduler-orchestrates-nothing", C.SCHEDULING, R.ORCHESTRATES, False),
    ],
)
class TestEachLayerNeedsItsCounterpart:
    def test_missing_counterpart_is_reported(
        self,
        rule_id: str,
        category: StackCategory,
        role: ConnectionRole,  # noqa: ARG002 - part of the shared parametrisation
        inbound: bool,  # noqa: ARG002 - part of the shared parametrisation
    ) -> None:
        project = project_of([component("subject", category)])
        (issue,) = check(rule(rule_id), project)
        assert issue.rule == rule_id
        assert issue.components == ("subject",)
        assert issue.message.startswith("'subject' is a")

    def test_present_counterpart_satisfies_it(
        self, rule_id: str, category: StackCategory, role: ConnectionRole, inbound: bool
    ) -> None:
        connection = edge("other", "subject", role) if inbound else edge("subject", "other", role)
        project = project_of(
            [component("subject", category), component("other", C.PROCESSING)], [connection]
        )
        assert check(rule(rule_id), project) == ()

    def test_a_connection_with_the_wrong_role_does_not_satisfy_it(
        self, rule_id: str, category: StackCategory, role: ConnectionRole, inbound: bool
    ) -> None:
        wrong = R.MONITORS if role is not R.MONITORS else R.DEPENDS_ON
        connection = edge("other", "subject", wrong) if inbound else edge("subject", "other", wrong)
        project = project_of(
            [component("subject", category), component("other", C.PROCESSING)], [connection]
        )
        assert check(rule(rule_id), project)


class TestVisualizationAcceptsEitherRole:
    def test_reads_from_also_satisfies_it(self) -> None:
        """A BI tool may read a table directly rather than issue SQL."""
        project = project_of(
            [component("superset", C.VISUALIZATION), component("wh", C.WAREHOUSE)],
            [edge("superset", "wh", R.READS_FROM)],
        )
        assert check(rule("deps.visualization-without-source"), project) == ()


class TestSeveralSubjects:
    def test_each_offending_component_gets_its_own_issue(self) -> None:
        project = project_of([component("k1", C.STREAMING), component("k2", C.STREAMING)])
        issues = check(rule("deps.streaming-without-consumer"), project)
        assert {issue.components for issue in issues} == {("k1",), ("k2",)}
