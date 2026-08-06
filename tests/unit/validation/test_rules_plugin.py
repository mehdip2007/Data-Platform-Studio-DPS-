"""Tests for the two rules that delegate to the plugin world.

Both take their port in the constructor rather than reading it from the context, which is exactly
what makes them testable here with a stub instead of a real plugin registry.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from dps.core.issues import Issue, Severity
from dps.core.model import Component, StackCategory
from dps.core.ports.component_rules import RuleContext
from dps.validation.rules.settings import PluginContributedRules, SettingsMatchSchema
from dps.validation.rules.technology import CategoryMismatch, UnknownTechnology
from tests.unit.validation.builders import FakeCatalog, check, component, project_of

C = StackCategory


class StubResolver:
    """Reports an issue for any setting whose value is the string 'bad'."""

    def __init__(self) -> None:
        self.seen: list[tuple[str, Mapping[str, Any]]] = []

    def schema_for(self, technology: str) -> Mapping[str, Any] | None:  # noqa: ARG002
        return None

    def validate_settings(self, technology: str, settings: Mapping[str, Any]) -> tuple[Issue, ...]:
        self.seen.append((technology, settings))
        return tuple(
            Issue(rule="settings.schema", message=f"{key} is bad", path=key)
            for key, value in settings.items()
            if value == "bad"
        )


class StubProvider:
    """Returns one issue per component, recording the context it was given."""

    def __init__(self) -> None:
        self.contexts: list[RuleContext] = []

    def issues_for(self, component: Component, context: RuleContext) -> tuple[Issue, ...]:
        self.contexts.append(context)
        return (
            Issue(
                rule="stub.rule",
                message=f"saw {component.id}",
                severity=Severity.INFO,
                components=(component.id,),
            ),
        )


class TestSettingsMatchSchema:
    def test_issues_are_attributed_to_their_component(self) -> None:
        resolver = StubResolver()
        project = project_of([component("db", C.STORAGE, settings={"host": "bad"})])
        (issue,) = check(SettingsMatchSchema(resolver), project, FakeCatalog.of(db=C.STORAGE))
        assert issue.components == ("db",)
        assert issue.path == "host"

    def test_clean_settings_produce_nothing(self) -> None:
        project = project_of([component("db", C.STORAGE, settings={"host": "fine"})])
        assert (
            check(SettingsMatchSchema(StubResolver()), project, FakeCatalog.of(db=C.STORAGE)) == ()
        )

    def test_settings_reach_the_resolver_as_plain_builtins(self) -> None:
        """The resolver may hand them to a JSON Schema validator, which knows no DPS types."""
        resolver = StubResolver()
        project = project_of([component("db", C.STORAGE, settings={"nested": {"list": [1, 2]}})])
        check(SettingsMatchSchema(resolver), project, FakeCatalog.of(db=C.STORAGE))
        (_, settings) = resolver.seen[0]
        assert isinstance(settings, dict)
        assert isinstance(settings["nested"], dict)
        assert isinstance(settings["nested"]["list"], list)

    def test_an_unknown_technology_is_skipped(self) -> None:
        """UnknownTechnology already reports it; saying it twice doubles the report."""
        resolver = StubResolver()
        project = project_of([component("mystery", C.STORAGE, settings={"host": "bad"})])
        assert check(SettingsMatchSchema(resolver), project, FakeCatalog()) == ()
        assert resolver.seen == [], "the resolver should not even be asked"

    def test_every_component_is_checked(self) -> None:
        resolver = StubResolver()
        project = project_of(
            [
                component("a", C.STORAGE, settings={"x": "bad"}),
                component("b", C.STORAGE, settings={"y": "bad"}),
            ]
        )
        issues = check(
            SettingsMatchSchema(resolver), project, FakeCatalog.of(a=C.STORAGE, b=C.STORAGE)
        )
        assert {issue.components for issue in issues} == {("a",), ("b",)}


class TestPluginContributedRules:
    def test_the_provider_is_consulted_for_every_component(self) -> None:
        provider = StubProvider()
        project = project_of([component("a"), component("b")])
        issues = check(PluginContributedRules(provider), project)
        assert len(issues) == 2
        assert {issue.message for issue in issues} == {"saw a", "saw b"}

    def test_the_provider_receives_the_whole_project(self) -> None:
        """The reason RuleContext exists rather than a bare component."""
        provider = StubProvider()
        project = project_of([component("a"), component("b")])
        check(PluginContributedRules(provider), project)
        assert provider.contexts[0].project is project
        assert provider.contexts[0].graph.node_ids == ("a", "b")

    def test_an_empty_project_asks_nothing(self) -> None:
        provider = StubProvider()
        assert check(PluginContributedRules(provider), project_of()) == ()
        assert provider.contexts == []

    def test_the_plugins_own_severity_is_preserved(self) -> None:
        project = project_of([component("a")])
        (issue,) = check(PluginContributedRules(StubProvider()), project)
        assert issue.severity is Severity.INFO


class TestUnknownTechnology:
    rule = UnknownTechnology()

    def test_a_known_technology_is_clean(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="postgres")])
        assert check(self.rule, project, FakeCatalog.of(postgres=C.STORAGE)) == ()

    def test_an_unknown_technology_is_an_error(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="postgrez")])
        (issue,) = check(self.rule, project, FakeCatalog())
        assert issue.rule == "technology.unknown"
        assert issue.severity is Severity.ERROR
        assert issue.components == ("db",)
        assert "postgrez" in issue.message
        assert "dps plugins list" in issue.remedy

    def test_each_unknown_component_is_reported(self) -> None:
        project = project_of([component("a"), component("b")])
        assert len(check(self.rule, project, FakeCatalog())) == 2


class TestCategoryMismatch:
    rule = CategoryMismatch()

    def test_agreement_is_clean(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="postgres")])
        assert check(self.rule, project, FakeCatalog.of(postgres=C.STORAGE)) == ()

    def test_disagreement_is_a_warning_naming_both_categories(self) -> None:
        project = project_of([component("db", C.WAREHOUSE, technology="postgres")])
        (issue,) = check(self.rule, project, FakeCatalog.of(postgres=C.STORAGE))
        assert issue.rule == "technology.category-mismatch"
        assert issue.severity is Severity.WARNING
        assert "warehouse" in issue.message
        assert "storage" in issue.message

    def test_an_unknown_technology_is_left_to_the_other_rule(self) -> None:
        project = project_of([component("db", C.WAREHOUSE, technology="mystery")])
        assert check(self.rule, project, FakeCatalog()) == ()
