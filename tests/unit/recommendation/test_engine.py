"""Tests for the engine and the report it produces."""

from __future__ import annotations

from collections.abc import Iterable

from dps.core.issues import Issue, Severity
from dps.core.model import ConnectionRole, Project, StackCategory
from dps.recommendation import RecommendationReport, Recommender, RejectedSuggestion, default_rules
from dps.recommendation.context import RecommendationContext
from dps.recommendation.suggestion import AddConnection, Suggestion, UpdateComponentTechnology
from dps.validation import Validator
from tests.unit.recommendation.builders import FakeCatalog, component, edge, project_of

C = StackCategory
R = ConnectionRole


class FixedRule:
    """A rule that returns whatever it was constructed with."""

    def __init__(self, rule_id: str, *suggestions: Suggestion) -> None:
        self.id = rule_id
        self.description = "A test rule."
        self._suggestions = suggestions

    def propose(self, context: RecommendationContext) -> Iterable[Suggestion]:  # noqa: ARG002
        return self._suggestions


class ExplodingRule:
    """A rule with a bug in it."""

    id = "test.explodes"
    description = "Raises, which a rule must never do."

    def propose(self, context: RecommendationContext) -> Iterable[Suggestion]:  # noqa: ARG002
        raise RuntimeError("rule is broken")


class TestRuleFailureIsolation:
    def test_a_rule_that_raises_becomes_a_failure(self) -> None:
        report = Recommender(rules=[ExplodingRule()]).recommend(project_of(), issues=())
        (failure,) = report.failures
        assert failure.rule == "recommendation.rule-failed"
        assert "test.explodes" in failure.message
        assert "RuntimeError: rule is broken" in failure.message

    def test_one_broken_rule_does_not_stop_the_others(self) -> None:
        project = project_of([component("a"), component("b")])
        good = AddConnection(id="s1", rule="test.fine", summary="s", connection=edge("a", "b"))
        catalog = FakeCatalog.of(a=C.PROCESSING, b=C.PROCESSING)
        report = Recommender(
            rules=[ExplodingRule(), FixedRule("test.fine", good)], catalog=catalog
        ).recommend(project, issues=())
        assert report.failures[0].rule == "recommendation.rule-failed"
        assert report.suggestions[0].id == "s1"


class TestSuggestionApplicationFailures:
    def test_a_suggestion_whose_apply_raises_becomes_a_failure(self) -> None:
        project = project_of([component("a")])
        broken = UpdateComponentTechnology(
            id="s1", rule="test.broken", summary="s", component_id="does-not-exist", technology="x"
        )
        report = Recommender(rules=[FixedRule("test.broken", broken)]).recommend(project, issues=())

        (failure,) = report.failures
        assert failure.rule == "recommendation.suggestion-failed"
        assert "s1" in failure.message
        assert failure.components == ("does-not-exist",)
        assert report.suggestions == ()
        assert report.rejected == ()


class TestVerification:
    def test_a_suggestion_that_introduces_no_new_error_is_accepted(self) -> None:
        project = project_of(
            [component("kafka", C.STREAMING), component("spark", C.PROCESSING)],
            [edge("spark", "kafka", R.WRITES_TO)],
        )
        proposal = AddConnection(
            id="s1",
            rule="test.consumer",
            summary="s",
            connection=edge("spark", "kafka", R.READS_FROM),
        )
        catalog = FakeCatalog.of(kafka=C.STREAMING, spark=C.PROCESSING)
        report = Recommender(
            rules=[FixedRule("test.consumer", proposal)], catalog=catalog
        ).recommend(project, issues=())
        assert report.suggestions == (proposal,)
        assert report.rejected == ()

    def test_a_suggestion_that_introduces_a_new_cycle_is_rejected(self) -> None:
        project = project_of([component("a"), component("b")], [edge("a", "b", R.DEPENDS_ON)])
        proposal = AddConnection(
            id="s1", rule="test.cycle", summary="s", connection=edge("b", "a", R.DEPENDS_ON)
        )
        report = Recommender(rules=[FixedRule("test.cycle", proposal)]).recommend(
            project, issues=()
        )

        assert report.suggestions == ()
        (rejected,) = report.rejected
        assert rejected.suggestion is proposal
        assert "graph.cycle" in rejected.reason

    def test_an_error_already_present_before_applying_does_not_cause_a_rejection(self) -> None:
        """Only *new* errors count - an existing one is not the suggestion's fault."""
        project = project_of(
            [component("a"), component("b"), component("c")],
            [edge("a", "b", R.DEPENDS_ON), edge("b", "a", R.DEPENDS_ON)],
        )
        original_errors = Validator().validate(project).errors
        assert any(issue.rule == "graph.cycle" for issue in original_errors)

        proposal = AddConnection(
            id="s1", rule="test.unrelated", summary="s", connection=edge("a", "c", R.DEPENDS_ON)
        )
        report = Recommender(rules=[FixedRule("test.unrelated", proposal)]).recommend(
            project, issues=original_errors
        )
        assert report.suggestions == (proposal,)

    def test_verification_uses_the_catalog_and_validator_the_recommender_was_given(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(postgres=C.STORAGE)
        validator = Validator(catalog=catalog)
        proposal = UpdateComponentTechnology(
            id="s1", rule="test.tech", summary="s", component_id="db", technology="postgres"
        )
        report = Recommender(
            rules=[FixedRule("test.tech", proposal)], catalog=catalog, validator=validator
        ).recommend(project, issues=())
        assert report.suggestions == (proposal,)


class TestDefaults:
    def test_the_default_rule_set_is_used_when_none_is_given(self) -> None:
        assert len(Recommender().rules) == len(default_rules())

    def test_every_default_rule_has_a_unique_namespaced_id(self) -> None:
        ids = [rule.id for rule in default_rules()]
        assert len(ids) == len(set(ids))
        assert all(rule_id.startswith("recommend.") for rule_id in ids)

    def test_the_engine_works_with_no_plugins_wired_in(self) -> None:
        """Permissive catalog by default, so it runs - it just has less to propose."""
        report = Recommender().recommend(Project(name="empty"), issues=())
        assert report.suggestions == ()
        assert report.failures == ()

    def test_explicit_rules_replace_the_defaults(self) -> None:
        recommender = Recommender(rules=[FixedRule("only.this")])
        assert [rule.id for rule in recommender.rules] == ["only.this"]

    def test_recommendation_never_mutates_the_project(self) -> None:
        project = project_of([component("a"), component("b")])
        before = project.model_dump()
        Recommender().recommend(project, issues=())
        assert project.model_dump() == before


class TestEndToEnd:
    def test_a_default_rule_proposes_a_real_fix(self) -> None:
        project = project_of([component("kafka", C.STREAMING), component("spark", C.PROCESSING)])
        issues = (
            Validator(catalog=FakeCatalog.of(kafka=C.STREAMING, spark=C.PROCESSING))
            .validate(project)
            .issues
        )
        report = Recommender(
            catalog=FakeCatalog.of(kafka=C.STREAMING, spark=C.PROCESSING)
        ).recommend(project, issues)
        ids = {s.rule for s in report.suggestions}
        assert "recommend.connect-streaming-consumer" in ids
        assert "recommend.connect-streaming-producer" in ids


class TestReport:
    def test_suggestions_are_sorted_by_rule_then_id(self) -> None:
        s1 = AddConnection(id="z", rule="b.rule", summary="s", connection=edge("a", "b"))
        s2 = AddConnection(id="a", rule="a.rule", summary="s", connection=edge("a", "b"))
        report = RecommendationReport.of([s1, s2])
        assert [s.id for s in report.suggestions] == ["a", "z"]

    def test_by_id_finds_an_accepted_suggestion(self) -> None:
        s1 = AddConnection(id="s1", rule="r", summary="s", connection=edge("a", "b"))
        report = RecommendationReport.of([s1])
        assert report.by_id("s1") is s1
        assert report.by_id("missing") is None

    def test_by_id_does_not_find_a_rejected_suggestion(self) -> None:
        s1 = AddConnection(id="s1", rule="r", summary="s", connection=edge("a", "b"))
        report = RecommendationReport.of([], rejected=[RejectedSuggestion(s1, "reason")])
        assert report.by_id("s1") is None

    def test_len_counts_accepted_suggestions_only(self) -> None:
        s1 = AddConnection(id="s1", rule="r", summary="s", connection=edge("a", "b"))
        s2 = AddConnection(id="s2", rule="r", summary="s", connection=edge("a", "c"))
        report = RecommendationReport.of([s1], rejected=[RejectedSuggestion(s2, "reason")])
        assert len(report) == 1

    def test_summary_counts_each_bucket(self) -> None:
        s1 = AddConnection(id="s1", rule="r", summary="s", connection=edge("a", "b"))
        s2 = AddConnection(id="s2", rule="r", summary="s", connection=edge("a", "c"))
        failure = Issue(rule="recommendation.rule-failed", message="m", severity=Severity.ERROR)
        report = RecommendationReport.of(
            [s1], rejected=[RejectedSuggestion(s2, "reason")], failures=[failure]
        )
        assert report.summary() == "1 suggestion, 1 rejected, 1 failed"

    def test_summary_of_an_empty_report(self) -> None:
        assert RecommendationReport().summary() == "no suggestions"

    def test_summary_pluralises_suggestions_only(self) -> None:
        s1 = AddConnection(id="s1", rule="r", summary="s", connection=edge("a", "b"))
        s2 = AddConnection(id="s2", rule="r", summary="s", connection=edge("a", "c"))
        report = RecommendationReport.of([s1, s2])
        assert report.summary() == "2 suggestions"
