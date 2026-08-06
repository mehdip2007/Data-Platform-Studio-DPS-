"""Validation over the real repository: the committed plugins and the committed example.

Everything else is exercised against synthetic fixtures. This is the check that the pieces fit:
plugins discovered from ``plugins/``, a capability module loaded by path, its rules given the real
project graph, and a report a human could act on.

Hermetic in the sense that matters - the plugin source is pointed at ``plugins/`` explicitly, so
nothing installed on the machine can change the answer.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dps.core.issues import Severity
from dps.core.model import (
    Component,
    Connection,
    ConnectionRole,
    Project,
    StackCategory,
)
from dps.core.serialization import load_project
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import FilesystemSource
from dps.validation import ValidationReport, Validator

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGINS_DIR = REPO_ROOT / "plugins"
EXAMPLE = REPO_ROOT / "docs" / "examples" / "minimal-lakehouse.yaml"

C = StackCategory
R = ConnectionRole

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def registry() -> Registry:
    return Registry(sources=[FilesystemSource([PLUGINS_DIR], use_defaults=False)])


@pytest.fixture(scope="module")
def validator(registry: Registry) -> Validator:
    return Validator(catalog=registry, settings=registry, component_rules=registry)


def validate(validator: Validator, project: Project) -> ValidationReport:
    return validator.validate(project)


class TestTheCommittedExample:
    """`docs/examples/minimal-lakehouse.yaml`, validated as a user would."""

    @pytest.fixture(scope="class")
    @classmethod
    def report(cls, validator: Validator) -> ValidationReport:
        return validator.validate(load_project(EXAMPLE))

    def test_it_reports_the_technologies_that_have_no_plugin(
        self, report: ValidationReport
    ) -> None:
        """The honest answer for a repository with two plugins. Documents the real state."""
        unknown = {
            issue.components[0] for issue in report.issues if issue.rule == "technology.unknown"
        }
        assert "minio" in unknown
        assert "kafka" in unknown
        assert "dbt" not in unknown, "dbt has a plugin, so it must resolve"

    def test_the_example_has_no_structural_defects(self, report: ValidationReport) -> None:
        """No cycles, no port conflicts, no orphans - the example is a sound architecture."""
        structural = {"graph.cycle", "graph.isolated-component", "ports.host-conflict"}
        assert structural.isdisjoint(report.rules_triggered())

    def test_it_notices_that_kafka_has_no_producer(self, report: ValidationReport) -> None:
        """A real finding: the example models consumers but no upstream writer."""
        assert "deps.streaming-without-producer" in report.rules_triggered()

    def test_every_issue_explains_itself(self, report: ValidationReport) -> None:
        for issue in report.issues:
            assert len(issue.message) > 40, f"{issue.rule} does not explain itself"
            assert issue.remedy, f"{issue.rule} offers no remedy"
            assert issue.rule

    def test_the_report_is_deterministic(self, validator: Validator) -> None:
        first = validator.validate(load_project(EXAMPLE))
        second = validator.validate(load_project(EXAMPLE))
        assert first == second


class TestTheDbtPluginContributesItsRules:
    """The capability seam, end to end: a filesystem plugin whose Python rules actually run."""

    @staticmethod
    def _dbt_project(*targets: str) -> Project:
        project = Project(name="dbt-demo").with_component(
            Component(id="dbt", technology="dbt", category=C.TRANSFORMATION)
        )
        for target in targets:
            project = project.with_component(
                Component(id=target, technology="clickhouse", category=C.WAREHOUSE)
            ).with_connection(Connection(source="dbt", target=target, role=R.WRITES_TO))
        return project

    def test_one_target_is_fine(self, validator: Validator) -> None:
        report = validate(validator, self._dbt_project("warehouse"))
        assert "dbt.ambiguous-target" not in report.rules_triggered()

    def test_two_targets_trigger_the_plugins_own_rule(self, validator: Validator) -> None:
        report = validate(validator, self._dbt_project("warehouse-a", "warehouse-b"))
        (issue,) = [i for i in report.issues if i.rule == "dbt.ambiguous-target"]
        assert issue.severity is Severity.ERROR
        assert issue.components == ("dbt", "warehouse-a", "warehouse-b")
        assert "exactly one target at a time" in issue.message
        assert issue.remedy

    def test_the_rule_saw_the_project_not_just_the_component(self, validator: Validator) -> None:
        """It had to inspect the categories of the components at the far end of each edge."""
        project = self._dbt_project("warehouse-a", "warehouse-b").with_component(
            Component(id="cache", technology="redis", category=C.STORAGE)
        )
        project = project.with_connection(
            Connection(source="dbt", target="cache", role=R.WRITES_TO)
        )
        (issue,) = [
            i for i in validate(validator, project).issues if i.rule == "dbt.ambiguous-target"
        ]
        assert "cache" not in issue.components, "storage is not a dbt target"

    def test_the_settings_rule_that_json_schema_could_not_explain(
        self, validator: Validator
    ) -> None:
        project = Project(name="p").with_component(
            Component(
                id="dbt",
                technology="dbt",
                category=C.TRANSFORMATION,
                settings={"materialization": "incremental", "full_refresh": True},
            )
        )
        (issue,) = [
            i
            for i in validate(validator, project).issues
            if i.rule == "dbt.full-refresh-with-incremental"
        ]
        assert issue.severity is Severity.WARNING
        assert "incremental in name only" in issue.message


class TestTheDbtSchemaStillDoesItsJob:
    def test_a_bad_value_is_caught_by_the_json_schema(self, validator: Validator) -> None:
        project = Project(name="p").with_component(
            Component(
                id="dbt",
                technology="dbt",
                category=C.TRANSFORMATION,
                settings={"threads": 999},
            )
        )
        (issue,) = [i for i in validate(validator, project).issues if i.rule == "settings.schema"]
        assert issue.path == "threads"
        assert issue.components == ("dbt",)

    def test_postgres_conditional_schema_rule_still_reads_well(self, validator: Validator) -> None:
        """The if/then that stayed in the schema, because its message is a real explanation."""
        project = Project(name="p").with_component(
            Component(
                id="db",
                technology="postgres",
                category=C.STORAGE,
                settings={"wal_level": "logical", "max_replication_slots": 0},
            )
        )
        (issue,) = [i for i in validate(validator, project).issues if i.rule == "settings.schema"]
        assert issue.path == "max_replication_slots"
        assert "minimum" in issue.message


class TestAWellFormedProjectPasses:
    def test_a_platform_built_from_the_committed_plugins_is_valid(
        self, validator: Validator
    ) -> None:
        """The positive case: everything DPS knows about, wired up correctly."""
        project = (
            Project(name="sound")
            .with_component(
                Component(
                    id="db",
                    technology="postgres",
                    category=C.STORAGE,
                    settings={"max_connections": 100},
                )
            )
            .with_component(
                Component(
                    id="models",
                    technology="dbt",
                    category=C.TRANSFORMATION,
                    settings={"target": "prod", "threads": 4},
                )
            )
            .with_component(Component(id="warehouse", technology="postgres", category=C.STORAGE))
            .with_connection(Connection(source="models", target="db", role=R.READS_FROM))
            .with_connection(Connection(source="models", target="warehouse", role=R.WRITES_TO))
        )
        report = validate(validator, project)
        assert report.is_valid, report.summary()
        assert report.issues == ()
