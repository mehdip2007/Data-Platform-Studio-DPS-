"""End-to-end check against the reference plugin committed in ``plugins/postgres``.

The plugin-SDK counterpart of ``test_example_project.py``: a real plugin directory, on disk, in the
repository, loaded the way a user's plugin would be. If the manifest format and the committed
example ever drift, this fails - which is what keeps the authoring guide honest.

Hermetic on purpose. The source is pointed at ``plugins/`` explicitly with ``use_defaults=False``,
so the result does not depend on what is installed on the machine running the tests.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from dps.core.model import Component, Project, StackCategory
from dps.core.ports.settings_schema import SettingsSchemaResolver
from dps.core.ports.technology_catalog import DeploymentProfile, TechnologyCatalog
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import FilesystemSource

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGINS_DIR = REPO_ROOT / "plugins"
POSTGRES = PLUGINS_DIR / "postgres"

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def registry() -> Registry:
    return Registry(sources=[FilesystemSource([PLUGINS_DIR], use_defaults=False)])


def test_the_reference_plugin_exists(registry: Registry) -> None:
    """A plugin needs nothing but a directory and a manifest."""
    assert (POSTGRES / "plugin.yaml").is_file()
    assert not list(POSTGRES.rglob("*.py")), "the reference plugin must need no Python"
    assert registry.get("postgres") is not None


def test_it_loads_without_failures_or_warnings(registry: Registry) -> None:
    assert registry.load_failures() == ()
    assert registry.get("postgres") is not None
    assert registry.plugins()[0].warnings == ()


def test_manifest_fields(registry: Registry) -> None:
    plugin = registry.get("postgres")
    assert plugin is not None
    manifest = plugin.manifest
    assert manifest.name == "postgres"
    assert manifest.manifest_version == 1
    assert manifest.category is StackCategory.STORAGE
    assert manifest.profile is DeploymentProfile.OLTP
    assert manifest.settings_schema_path == "schemas/settings.json"
    assert manifest.python_module is None, "python_module lands in M3"
    assert manifest.templates == {"docker-compose": "templates/docker-compose.yml.j2"}, (
        "postgres declares its docker-compose template (M5)"
    )


def test_the_committed_schema_is_valid_json(registry: Registry) -> None:
    loaded = json.loads((POSTGRES / "schemas" / "settings.json").read_text(encoding="utf-8"))
    assert loaded["type"] == "object"
    assert registry.schema_for("postgres") == loaded


class TestSettingsValidation:
    """The registry is a real SettingsSchemaResolver, not the permissive default."""

    def test_valid_settings_pass(self, registry: Registry) -> None:
        assert (
            registry.validate_settings(
                "postgres",
                {"max_connections": 200, "extensions": ["pgcrypto"], "wal_level": "replica"},
            )
            == ()
        )

    def test_wrong_type_is_rejected(self, registry: Registry) -> None:
        issues = registry.validate_settings("postgres", {"max_connections": "lots"})
        assert len(issues) == 1
        assert issues[0].path == "max_connections"

    def test_out_of_range_is_rejected(self, registry: Registry) -> None:
        assert registry.validate_settings("postgres", {"max_connections": 0})

    def test_unknown_key_is_rejected_not_ignored(self, registry: Registry) -> None:
        issues = registry.validate_settings("postgres", {"max_conections": 100})
        assert len(issues) == 1

    def test_conditional_rule_fires(self, registry: Registry) -> None:
        """`wal_level: logical` needs a replication slot - expressed in JSON Schema, not Python."""
        issues = registry.validate_settings(
            "postgres", {"wal_level": "logical", "max_replication_slots": 0}
        )
        assert issues, "logical replication with no slots must be rejected"

    def test_the_same_settings_are_fine_at_a_lower_wal_level(self, registry: Registry) -> None:
        assert (
            registry.validate_settings(
                "postgres", {"wal_level": "replica", "max_replication_slots": 0}
            )
            == ()
        )

    def test_every_issue_is_reported_not_just_the_first(self, registry: Registry) -> None:
        issues = registry.validate_settings("postgres", {"max_connections": "lots", "timezone": 42})
        assert {issue.path for issue in issues} == {"max_connections", "timezone"}


class TestPortsAreSatisfied:
    def test_registry_is_a_settings_schema_resolver(self, registry: Registry) -> None:
        assert isinstance(registry, SettingsSchemaResolver)

    def test_registry_is_a_technology_catalog(self, registry: Registry) -> None:
        assert isinstance(registry, TechnologyCatalog)

    def test_the_core_sees_only_the_projection(self, registry: Registry) -> None:
        """What the recommendation engine gets: no templates, no schema, no plugin directory."""
        profile = registry.profile_for("postgres")
        assert profile is not None
        assert profile.technology == "postgres"
        assert profile.category is StackCategory.STORAGE
        assert profile.profile is DeploymentProfile.OLTP
        assert not hasattr(profile, "templates")
        assert not hasattr(profile, "plugin_dir")


def test_a_project_can_use_the_reference_plugin(registry: Registry) -> None:
    """The whole point: a Component names the plugin, and the plugin validates its settings."""
    project = Project(name="demo").with_component(
        Component(
            id="db",
            technology="postgres",
            category=StackCategory.STORAGE,
            settings={"max_connections": 200},
        )
    )
    component = project.component("db")
    profile = registry.profile_for(component.technology)
    assert profile is not None
    assert profile.category is component.category
    assert registry.validate_settings(component.technology, component.settings) == ()
