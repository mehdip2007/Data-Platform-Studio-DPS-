"""Tests for the engine and the report it produces."""

from __future__ import annotations

from collections.abc import Iterable

from dps.core.issues import Issue, Severity
from dps.core.model import ConnectionRole, PortBinding, Project, StackCategory
from dps.core.ports.component_rules import RuleContext
from dps.validation import ValidationReport, Validator, default_rules
from tests.unit.validation.builders import FakeCatalog, component, edge, project_of

C = StackCategory


class FixedRule:
    """A rule that returns whatever it was constructed with."""

    def __init__(self, rule_id: str, *issues: Issue) -> None:
        self.id = rule_id
        self.description = "A test rule."
        self._issues = issues

    def check(self, context: RuleContext) -> Iterable[Issue]:  # noqa: ARG002
        return self._issues


class ExplodingRule:
    """A rule with a bug in it."""

    id = "test.explodes"
    description = "Raises, which a rule must never do."

    def check(self, context: RuleContext) -> Iterable[Issue]:  # noqa: ARG002
        raise RuntimeError("rule is broken")


class TestRuleFailureIsolation:
    def test_a_rule_that_raises_becomes_an_issue(self) -> None:
        report = Validator(rules=[ExplodingRule()]).validate(project_of())
        (issue,) = report.issues
        assert issue.rule == "engine.rule-failed"
        assert "test.explodes" in issue.message
        assert "RuntimeError: rule is broken" in issue.message
        assert "defect in the rule, not in the project" in issue.remedy

    def test_one_broken_rule_does_not_stop_the_others(self) -> None:
        good = Issue(rule="test.fine", message="found something")
        report = Validator(rules=[ExplodingRule(), FixedRule("test.fine", good)]).validate(
            project_of()
        )
        assert {issue.rule for issue in report.issues} == {"engine.rule-failed", "test.fine"}

    def test_a_rule_that_raises_lazily_is_still_caught(self) -> None:
        """Generators do not run until consumed, so the engine must materialise inside its try."""

        class LazilyExploding:
            id = "test.lazy"
            description = "Raises on iteration."

            def check(self, context: RuleContext) -> Iterable[Issue]:  # noqa: ARG002
                def generate() -> Iterable[Issue]:
                    raise ValueError("boom")
                    yield  # type: ignore[unreachable]  # pragma: no cover

                return generate()

        report = Validator(rules=[LazilyExploding()]).validate(project_of())
        assert report.issues[0].rule == "engine.rule-failed"


class TestDefaults:
    def test_the_default_rule_set_is_used_when_none_is_given(self) -> None:
        assert len(Validator().rules) == len(default_rules())

    def test_every_default_rule_has_a_unique_namespaced_id(self) -> None:
        ids = [rule.id for rule in default_rules()]
        assert len(ids) == len(set(ids))
        assert all("." in rule_id for rule_id in ids)

    def test_the_engine_works_with_no_plugins_wired_in(self) -> None:
        """Permissive ports by default, so it runs - it just has less to say."""
        project = project_of([component("a"), component("b")], [edge("a", "b")])
        report = Validator().validate(project)
        assert report.rules_triggered() == ("technology.unknown",)

    def test_an_empty_project_is_valid(self) -> None:
        assert Validator().validate(Project(name="empty")).is_valid

    def test_explicit_rules_replace_the_defaults(self) -> None:
        validator = Validator(rules=[FixedRule("only.this")])
        assert [rule.id for rule in validator.rules] == ["only.this"]


class TestEndToEnd:
    def test_a_healthy_project_is_valid(self) -> None:
        project = project_of(
            [
                component("kafka", C.STREAMING),
                component("app", C.PROCESSING),
                component("spark", C.PROCESSING),
            ],
            [
                edge("app", "kafka", ConnectionRole.WRITES_TO),
                edge("spark", "kafka", ConnectionRole.READS_FROM),
            ],
        )
        catalog = FakeCatalog.of(kafka=C.STREAMING, app=C.PROCESSING, spark=C.PROCESSING)
        report = Validator(catalog=catalog).validate(project)
        assert report.is_valid
        assert report.issues == ()

    def test_several_rules_can_fire_at_once(self) -> None:
        project = project_of(
            [
                component("kafka", C.STREAMING),
                component("a", ports=(PortBinding(name="w", container_port=80, host_port=80),)),
                component("b", ports=(PortBinding(name="w", container_port=80, host_port=80),)),
            ]
        )
        catalog = FakeCatalog.of(kafka=C.STREAMING, a=C.PROCESSING, b=C.PROCESSING)
        triggered = Validator(catalog=catalog).validate(project).rules_triggered()
        assert "ports.host-conflict" in triggered
        assert "deps.streaming-without-consumer" in triggered
        assert "graph.isolated-component" in triggered

    def test_validation_never_mutates_the_project(self) -> None:
        project = project_of([component("a"), component("b")])
        before = project.model_dump()
        Validator().validate(project)
        assert project.model_dump() == before


class TestReport:
    @staticmethod
    def _report() -> ValidationReport:
        return ValidationReport.of(
            [
                Issue(rule="z.info", message="m", severity=Severity.INFO, components=("c",)),
                Issue(rule="a.error", message="m", components=("b",)),
                Issue(rule="m.warn", message="m", severity=Severity.WARNING, components=("a",)),
                Issue(rule="a.error", message="m", components=("a",)),
            ]
        )

    def test_issues_are_sorted_by_severity_then_rule_then_component(self) -> None:
        report = self._report()
        assert [(i.rule, i.components) for i in report.issues] == [
            ("a.error", ("a",)),
            ("a.error", ("b",)),
            ("m.warn", ("a",)),
            ("z.info", ("c",)),
        ]

    def test_ordering_does_not_depend_on_input_order(self) -> None:
        forward = ValidationReport.of(self._report().issues)
        backward = ValidationReport.of(reversed(self._report().issues))
        assert forward == backward

    def test_severity_accessors(self) -> None:
        report = self._report()
        assert len(report.errors) == 2
        assert len(report.warnings) == 1
        assert len(report.infos) == 1

    def test_validity_ignores_warnings_and_info(self) -> None:
        soft = ValidationReport.of(
            [
                Issue(rule="a", message="m", severity=Severity.WARNING),
                Issue(rule="b", message="m", severity=Severity.INFO),
            ]
        )
        assert soft.is_valid
        assert not self._report().is_valid

    def test_an_empty_report_is_valid(self) -> None:
        assert ValidationReport().is_valid
        assert len(ValidationReport()) == 0

    def test_for_component(self) -> None:
        assert len(self._report().for_component("a")) == 2
        assert self._report().for_component("nope") == ()

    def test_by_component_lists_an_issue_under_every_component_it_names(self) -> None:
        report = ValidationReport.of(
            [Issue(rule="ports.host-conflict", message="m", components=("a", "b"))]
        )
        grouped = report.by_component()
        assert set(grouped) == {"a", "b"}
        assert grouped["a"] == grouped["b"]

    def test_by_component_files_project_level_issues_under_the_empty_key(self) -> None:
        report = ValidationReport.of([Issue(rule="engine.rule-failed", message="m")])
        assert list(report.by_component()) == [""]

    def test_by_component_is_sorted(self) -> None:
        report = ValidationReport.of(
            [
                Issue(rule="a", message="m", components=("z",)),
                Issue(rule="a", message="m", components=("b",)),
            ]
        )
        assert list(report.by_component()) == ["b", "z"]

    def test_rules_triggered_is_sorted_and_deduplicated(self) -> None:
        assert self._report().rules_triggered() == ("a.error", "m.warn", "z.info")

    def test_summary_counts_each_severity(self) -> None:
        assert self._report().summary() == "2 errors, 1 warning, 1 info"

    def test_summary_of_a_clean_report(self) -> None:
        assert ValidationReport().summary() == "no problems found"

    def test_summary_pluralises_only_where_it_should(self) -> None:
        one = ValidationReport.of([Issue(rule="a", message="m")])
        assert one.summary() == "1 error"
