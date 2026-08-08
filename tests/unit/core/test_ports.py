"""Tests for the seams the core declares and outer layers implement."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from dps.core.issues import Issue, Severity
from dps.core.model import Component, Project, StackCategory
from dps.core.ports import (
    ComponentRuleProvider,
    NoComponentRules,
    PermissiveSettingsResolver,
    PermissiveTemplateProvider,
    RuleContext,
    SettingsSchemaResolver,
    TemplateProvider,
    context_for,
)


class TestIssue:
    def test_renders_severity_rule_and_location(self) -> None:
        issue = Issue(rule="settings.schema", message="must be positive", path="replicas")
        assert str(issue) == "[error] settings.schema replicas: must be positive"

    def test_renders_the_component_when_there_is_one(self) -> None:
        issue = Issue(rule="graph.cycle", message="cannot start", components=("db",))
        assert str(issue) == "[error] graph.cycle db: cannot start"

    def test_project_level_issue_has_no_location(self) -> None:
        assert str(Issue(rule="x", message="y")) == "[error] x y"

    def test_remedy_is_not_run_onto_the_summary_line(self) -> None:
        """It is a separate field so a consumer can render it separately."""
        issue = Issue(rule="x", message="broken", remedy="Fix it.")
        assert str(issue) == "[error] x broken"
        assert issue.remedy == "Fix it."

    def test_defaults_to_error_so_severity_is_an_opt_down(self) -> None:
        """A rule author who has not thought about severity gets the loud answer."""
        assert Issue(rule="x", message="y").severity is Severity.ERROR
        assert Issue(rule="x", message="y").is_error

    def test_warnings_and_info_are_not_errors(self) -> None:
        assert not Issue(rule="x", message="y", severity=Severity.WARNING).is_error
        assert not Issue(rule="x", message="y", severity=Severity.INFO).is_error

    def test_is_an_immutable_value(self) -> None:
        issue = Issue(rule="x", message="y")
        assert issue == Issue(rule="x", message="y")
        assert hash(issue) == hash(Issue(rule="x", message="y"))
        with pytest.raises(AttributeError):
            issue.rule = "z"  # type: ignore[misc]


class TestSeverityOrdering:
    def test_errors_sort_before_warnings_before_info(self) -> None:
        assert Severity.ERROR.rank < Severity.WARNING.rank < Severity.INFO.rank

    def test_sort_key_orders_by_severity_then_rule_then_component(self) -> None:
        issues = [
            Issue(rule="b", message="m", severity=Severity.INFO),
            Issue(rule="a", message="m", components=("z",)),
            Issue(rule="a", message="m", components=("a",)),
            Issue(rule="c", message="m", severity=Severity.WARNING),
        ]
        ordered = sorted(issues, key=lambda i: i.sort_key)
        assert [(i.rule, i.components) for i in ordered] == [
            ("a", ("a",)),
            ("a", ("z",)),
            ("c", ()),
            ("b", ()),
        ]


class TestLocated:
    def test_attributes_an_issue_to_a_component(self) -> None:
        located = Issue(rule="settings.schema", message="bad", path="port").located("db")
        assert located.components == ("db",)
        assert located.path == "port"

    def test_is_idempotent(self) -> None:
        issue = Issue(rule="x", message="y", components=("db",))
        assert issue.located("db") is issue

    def test_prepends_rather_than_replaces(self) -> None:
        issue = Issue(rule="x", message="y", components=("other",))
        assert issue.located("db").components == ("db", "other")


class TestPermissiveResolver:
    def test_satisfies_the_protocol(self) -> None:
        resolver: SettingsSchemaResolver = PermissiveSettingsResolver()
        assert isinstance(resolver, SettingsSchemaResolver)

    def test_knows_no_schemas(self) -> None:
        assert PermissiveSettingsResolver().schema_for("postgres") is None

    def test_rejects_nothing(self) -> None:
        assert PermissiveSettingsResolver().validate_settings("postgres", {"anything": 1}) == ()


class TestNoComponentRules:
    def test_satisfies_the_protocol(self) -> None:
        provider: ComponentRuleProvider = NoComponentRules()
        assert isinstance(provider, ComponentRuleProvider)

    def test_supplies_nothing(self) -> None:
        project = Project(name="demo")
        component = Component(id="db", technology="postgres", category=StackCategory.STORAGE)
        assert NoComponentRules().issues_for(component, context_for(project)) == ()


class TestPermissiveTemplateProvider:
    def test_satisfies_the_protocol(self) -> None:
        provider: TemplateProvider = PermissiveTemplateProvider()
        assert isinstance(provider, TemplateProvider)

    def test_knows_no_templates(self) -> None:
        assert PermissiveTemplateProvider().template_for("postgres", "docker-compose") is None


class TestRuleContext:
    def test_carries_the_project_and_derives_the_graph(self) -> None:
        project = Project(name="demo").with_component(
            Component(id="db", technology="postgres", category=StackCategory.STORAGE)
        )
        context = context_for(project)
        assert context.project is project
        assert context.graph.node_ids == ("db",)

    def test_defaults_to_a_catalog_that_knows_nothing(self) -> None:
        assert context_for(Project(name="demo")).catalog.profile_for("postgres") is None

    def test_is_immutable(self) -> None:
        context = context_for(Project(name="demo"))
        with pytest.raises(AttributeError):
            context.project = Project(name="other")  # type: ignore[misc]


class TestProtocolConformance:
    def test_a_plugin_style_resolver_satisfies_the_settings_protocol(self) -> None:
        """The shape the registry implements, checked here so the port cannot drift."""

        class FakeRegistry:
            def schema_for(self, technology: str) -> Mapping[str, Any] | None:
                if technology != "postgres":
                    return None
                return {"type": "object", "properties": {"max_connections": {"type": "integer"}}}

            def validate_settings(
                self, technology: str, settings: Mapping[str, Any]
            ) -> tuple[Issue, ...]:
                if self.schema_for(technology) is None:
                    return (
                        Issue(
                            rule="settings.unknown-technology",
                            message=f"unknown technology {technology!r}",
                        ),
                    )
                if not isinstance(settings.get("max_connections", 1), int):
                    return (
                        Issue(
                            rule="settings.schema",
                            message="must be an integer number of slots",
                            path="max_connections",
                        ),
                    )
                return ()

        registry: SettingsSchemaResolver = FakeRegistry()
        assert isinstance(registry, SettingsSchemaResolver)
        assert registry.validate_settings("postgres", {"max_connections": 100}) == ()
        assert len(registry.validate_settings("clickhouse", {})) == 1
        assert registry.validate_settings("postgres", {"max_connections": "lots"})[0].path == (
            "max_connections"
        )

    def test_a_plugin_style_rule_provider_satisfies_the_rules_protocol(self) -> None:
        class FakeProvider:
            def issues_for(self, component: Component, context: RuleContext) -> tuple[Issue, ...]:
                if context.graph.is_isolated(component.id):
                    return (
                        Issue(
                            rule="fake.isolated",
                            message="nothing is wired to this",
                            severity=Severity.WARNING,
                            components=(component.id,),
                        ),
                    )
                return ()

        provider: ComponentRuleProvider = FakeProvider()
        assert isinstance(provider, ComponentRuleProvider)

        project = Project(name="demo").with_component(
            Component(id="db", technology="postgres", category=StackCategory.STORAGE)
        )
        issues = provider.issues_for(project.component("db"), context_for(project))
        assert len(issues) == 1
        assert issues[0].severity is Severity.WARNING

    def test_a_plugin_style_provider_satisfies_the_template_protocol(self) -> None:
        class FakeRegistry:
            def template_for(self, technology: str, target: str) -> str | None:
                if technology == "postgres" and target == "docker-compose":
                    return "image: postgres:16\n"
                return None

        registry: TemplateProvider = FakeRegistry()
        assert isinstance(registry, TemplateProvider)
        assert registry.template_for("postgres", "docker-compose") == "image: postgres:16\n"
        assert registry.template_for("postgres", "helm") is None
