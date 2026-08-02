"""Tests for the plugin seam the core declares and M2 will implement."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from dps.core.ports import PermissiveSettingsResolver, SettingsIssue, SettingsSchemaResolver


class TestSettingsIssue:
    def test_renders_severity_and_location(self) -> None:
        issue = SettingsIssue(path="settings.replicas", message="must be positive")
        assert str(issue) == "[error] settings.replicas: must be positive"

    def test_root_level_issue_has_a_readable_location(self) -> None:
        assert str(SettingsIssue(path="", message="unknown technology")) == (
            "[error] <root>: unknown technology"
        )

    def test_severity_can_be_a_warning(self) -> None:
        assert SettingsIssue(path="a", message="b", severity="warning").severity == "warning"

    def test_is_an_immutable_value(self) -> None:
        issue = SettingsIssue(path="a", message="b")
        assert issue == SettingsIssue(path="a", message="b")
        assert hash(issue) == hash(SettingsIssue(path="a", message="b"))


class TestPermissiveResolver:
    def test_satisfies_the_protocol(self) -> None:
        resolver: SettingsSchemaResolver = PermissiveSettingsResolver()
        assert isinstance(resolver, SettingsSchemaResolver)

    def test_knows_no_schemas(self) -> None:
        assert PermissiveSettingsResolver().schema_for("postgres") is None

    def test_rejects_nothing(self) -> None:
        assert PermissiveSettingsResolver().validate_settings("postgres", {"anything": 1}) == ()


class TestProtocolConformance:
    def test_a_plugin_style_resolver_satisfies_the_protocol(self) -> None:
        """The shape M2's registry will implement, checked here so the port cannot drift."""

        class FakeRegistry:
            def schema_for(self, technology: str) -> Mapping[str, Any] | None:
                if technology != "postgres":
                    return None
                return {"type": "object", "properties": {"max_connections": {"type": "integer"}}}

            def validate_settings(
                self, technology: str, settings: Mapping[str, Any]
            ) -> tuple[SettingsIssue, ...]:
                if self.schema_for(technology) is None:
                    return (SettingsIssue(path="", message=f"unknown technology {technology!r}"),)
                if not isinstance(settings.get("max_connections", 1), int):
                    return (
                        SettingsIssue(
                            path="max_connections", message="must be an integer number of slots"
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
