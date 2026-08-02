"""Tests for the Project aggregate root: invariants, queries and derivations."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from pydantic import ValidationError

from dps.core.errors import ComponentNotFoundError, UnsupportedSchemaVersionError
from dps.core.model import (
    SCHEMA_VERSION,
    Component,
    Connection,
    ConnectionRole,
    Environment,
    EnvironmentKind,
    Project,
    StackCategory,
)

ComponentFactory = Callable[..., Component]
ConnectionFactory = Callable[..., Connection]


class TestInvariants:
    def test_empty_project_is_valid(self) -> None:
        project = Project(name="empty")
        assert project.components == ()
        assert project.schema_version == SCHEMA_VERSION

    def test_rejects_duplicate_component_ids(self, make_component: ComponentFactory) -> None:
        with pytest.raises(ValidationError, match="Duplicate component id"):
            Project(
                name="demo",
                components=(make_component("postgres"), make_component("postgres")),
            )

    def test_rejects_connection_to_unknown_target(
        self, make_component: ComponentFactory, make_connection: ConnectionFactory
    ) -> None:
        with pytest.raises(ValidationError, match="unknown component 'postgres'"):
            Project(
                name="demo",
                components=(make_component("airflow", technology="airflow"),),
                connections=(make_connection(),),
            )

    def test_rejects_connection_from_unknown_source(
        self, make_component: ComponentFactory, make_connection: ConnectionFactory
    ) -> None:
        with pytest.raises(ValidationError, match="unknown component 'airflow'"):
            Project(
                name="demo",
                components=(make_component("postgres"),),
                connections=(make_connection(),),
            )

    def test_rejects_duplicate_connections(
        self, make_component: ComponentFactory, make_connection: ConnectionFactory
    ) -> None:
        with pytest.raises(ValidationError, match="Duplicate connection"):
            Project(
                name="demo",
                components=(
                    make_component("postgres"),
                    make_component("airflow", technology="airflow"),
                ),
                connections=(make_connection(), make_connection()),
            )

    def test_allows_two_roles_between_the_same_pair(
        self, make_component: ComponentFactory, make_connection: ConnectionFactory
    ) -> None:
        project = Project(
            name="demo",
            components=(
                make_component("postgres"),
                make_component("airflow", technology="airflow"),
            ),
            connections=(
                make_connection(role=ConnectionRole.WRITES_TO),
                make_connection(role=ConnectionRole.READS_FROM),
            ),
        )
        assert len(project.connections) == 2

    def test_rejects_duplicate_environment_names(self) -> None:
        with pytest.raises(ValidationError, match="Duplicate environment name"):
            Project(
                name="demo",
                environments=(
                    Environment(name="local", kind=EnvironmentKind.LOCAL),
                    Environment(name="local", kind=EnvironmentKind.DEVELOPMENT),
                ),
            )

    def test_rejects_unknown_schema_version(self) -> None:
        with pytest.raises(UnsupportedSchemaVersionError, match="Upgrade DPS"):
            Project(name="demo", schema_version=SCHEMA_VERSION + 1)

    def test_rejects_invalid_project_name(self) -> None:
        with pytest.raises(ValidationError):
            Project(name="Not A Slug")


class TestQueries:
    def test_component_lookup(self, two_component_project: Project) -> None:
        assert two_component_project.component("postgres").technology == "postgres"
        assert two_component_project.has_component("postgres")
        assert not two_component_project.has_component("kafka")

    def test_missing_component_error_lists_known_ids(self, two_component_project: Project) -> None:
        with pytest.raises(ComponentNotFoundError) as caught:
            two_component_project.component("kafka")
        assert caught.value.component_id == "kafka"
        assert "postgres" in str(caught.value)
        assert not str(caught.value).startswith("'")

    def test_component_ids_preserve_declaration_order(self, two_component_project: Project) -> None:
        assert two_component_project.component_ids == ("postgres", "airflow")

    def test_components_in_category(self, two_component_project: Project) -> None:
        storage = two_component_project.components_in(StackCategory.STORAGE)
        assert [component.id for component in storage] == ["postgres"]
        assert two_component_project.components_in(StackCategory.LAKEHOUSE) == ()

    def test_connections_by_endpoint(self, two_component_project: Project) -> None:
        assert len(two_component_project.connections_from("airflow")) == 1
        assert len(two_component_project.connections_to("postgres")) == 1
        assert two_component_project.connections_from("postgres") == ()

    def test_environment_lookup(self, two_component_project: Project) -> None:
        assert two_component_project.environment("local").kind is EnvironmentKind.LOCAL
        with pytest.raises(KeyError, match="No environment named 'prod'"):
            two_component_project.environment("prod")

    def test_label_falls_back_to_name(self) -> None:
        assert Project(name="demo").label == "demo"
        assert Project(name="demo", display_name="Demo").label == "Demo"


class TestDerivations:
    def test_with_component_returns_a_new_project(
        self, two_component_project: Project, make_component: ComponentFactory
    ) -> None:
        derived = two_component_project.with_component(
            make_component("kafka", technology="kafka", category=StackCategory.STREAMING)
        )
        assert derived is not two_component_project
        assert len(two_component_project.components) == 2
        assert derived.component_ids == ("postgres", "airflow", "kafka")

    def test_with_component_revalidates(
        self, two_component_project: Project, make_component: ComponentFactory
    ) -> None:
        with pytest.raises(ValidationError, match="Duplicate component id"):
            two_component_project.with_component(make_component("postgres"))

    def test_with_updated_component_replaces_in_place(
        self, two_component_project: Project, make_component: ComponentFactory
    ) -> None:
        derived = two_component_project.with_updated_component(
            make_component("postgres", version="16")
        )
        assert derived.component("postgres").version == "16"
        assert derived.component_ids == two_component_project.component_ids

    def test_with_updated_component_requires_an_existing_id(
        self, two_component_project: Project, make_component: ComponentFactory
    ) -> None:
        with pytest.raises(ComponentNotFoundError):
            two_component_project.with_updated_component(make_component("kafka"))

    def test_without_component_also_removes_its_connections(
        self, two_component_project: Project
    ) -> None:
        derived = two_component_project.without_component("postgres")
        assert derived.component_ids == ("airflow",)
        assert derived.connections == ()

    def test_without_component_requires_an_existing_id(
        self, two_component_project: Project
    ) -> None:
        with pytest.raises(ComponentNotFoundError):
            two_component_project.without_component("kafka")

    def test_with_connection(self, two_component_project: Project) -> None:
        derived = two_component_project.with_connection(
            Connection(source="airflow", target="postgres", role=ConnectionRole.READS_FROM)
        )
        assert len(derived.connections) == 2
        assert len(two_component_project.connections) == 1

    def test_with_connection_rejects_unknown_endpoint(self, two_component_project: Project) -> None:
        with pytest.raises(ValidationError, match="unknown component 'kafka'"):
            two_component_project.with_connection(
                Connection(source="airflow", target="kafka", role=ConnectionRole.READS_FROM)
            )

    def test_without_connection_removes_by_key(
        self, two_component_project: Project, make_connection: ConnectionFactory
    ) -> None:
        derived = two_component_project.without_connection(make_connection())
        assert derived.connections == ()

    def test_without_connection_is_a_no_op_when_absent(
        self, two_component_project: Project, make_connection: ConnectionFactory
    ) -> None:
        derived = two_component_project.without_connection(
            make_connection(role=ConnectionRole.MONITORS)
        )
        assert derived == two_component_project

    def test_environment_derivations(self, two_component_project: Project) -> None:
        added = two_component_project.with_environment(
            Environment(name="prod", kind=EnvironmentKind.PRODUCTION)
        )
        assert [env.name for env in added.environments] == ["local", "prod"]
        removed = added.without_environment("local")
        assert [env.name for env in removed.environments] == ["prod"]
        assert removed.without_environment("nope") == removed

    def test_with_environment_rejects_a_duplicate_name(
        self, two_component_project: Project
    ) -> None:
        with pytest.raises(ValidationError, match="Duplicate environment name"):
            two_component_project.with_environment(
                Environment(name="local", kind=EnvironmentKind.PRODUCTION)
            )

    def test_derivation_preserves_unrelated_fields(
        self, two_component_project: Project, make_component: ComponentFactory
    ) -> None:
        derived = two_component_project.with_component(
            make_component("kafka", technology="kafka", category=StackCategory.STREAMING)
        )
        assert derived.display_name == two_component_project.display_name
        assert derived.environments == two_component_project.environments

    def test_chained_derivations_build_a_platform(self) -> None:
        project = (
            Project(name="lakehouse")
            .with_component(
                Component(id="minio", technology="minio", category=StackCategory.STORAGE)
            )
            .with_component(
                Component(id="spark", technology="spark", category=StackCategory.PROCESSING)
            )
            .with_connection(
                Connection(source="spark", target="minio", role=ConnectionRole.WRITES_TO)
            )
        )
        assert project.graph.topological_order() == ("minio", "spark")
