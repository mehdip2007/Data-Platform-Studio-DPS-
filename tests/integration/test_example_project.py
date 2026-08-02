"""End-to-end check against the example project shipped in the docs.

This is the closest thing the milestone has to a deployment: a real, hand-reviewable project file
is loaded from disk, queried the way a generator will query it, and written back out. If the model
and the committed example ever drift, this fails - which keeps the documentation honest.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from dps.core.model import ConnectionRole, Project, StackCategory
from dps.core.serialization import dump_project, load_project

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLE = REPO_ROOT / "docs" / "examples" / "minimal-lakehouse.yaml"

pytestmark = pytest.mark.integration


@pytest.fixture(scope="module")
def example() -> Project:
    return load_project(EXAMPLE)


def test_example_loads(example: Project) -> None:
    assert example.name == "minimal-lakehouse"
    assert len(example.components) == 9
    assert len(example.connections) == 10
    assert len(example.environments) == 2


def test_committed_file_is_canonical(example: Project) -> None:
    """The example must already be in canonical form, or every regeneration is a diff."""
    assert dump_project(example) == EXAMPLE.read_text(encoding="utf-8")


def test_every_stack_layer_resolves(example: Project) -> None:
    for category in (
        StackCategory.STORAGE,
        StackCategory.STREAMING,
        StackCategory.PROCESSING,
        StackCategory.TRANSFORMATION,
        StackCategory.SCHEDULING,
        StackCategory.WAREHOUSE,
        StackCategory.VISUALIZATION,
        StackCategory.MONITORING,
        StackCategory.OBSERVABILITY,
    ):
        assert example.components_in(category), category


def test_startup_order_respects_the_data_flow(example: Project) -> None:
    order = example.graph.topological_order()
    position = {component_id: index for index, component_id in enumerate(order)}
    assert position["kafka"] < position["spark"]
    assert position["minio"] < position["spark"]
    assert position["clickhouse"] < position["dbt"]
    assert position["dbt"] < position["airflow"]
    assert position["prometheus"] < position["grafana"]


def test_no_component_is_orphaned(example: Project) -> None:
    graph = example.graph
    assert [cid for cid in example.component_ids if graph.is_isolated(cid)] == []


def test_data_flow_can_be_narrated(example: Project) -> None:
    """The shape the documentation generator will walk in M5."""
    consumers = [
        connection.source
        for connection in example.connections_to("kafka")
        if connection.role is ConnectionRole.READS_FROM
    ]
    assert consumers == ["spark"]


def test_no_secret_values_are_stored(example: Project) -> None:
    """Structural guarantee: a SecretRef has nowhere to put a value."""
    keys = [secret.key for component in example.components for secret in component.secrets]
    assert "MINIO_ROOT_PASSWORD" in keys
    for component in example.components:
        for secret in component.secrets:
            assert not hasattr(secret, "value")


def test_host_ports_are_declared_only_where_intended(example: Project) -> None:
    published = {
        (component.id, port.name)
        for component in example.components
        for port in component.ports
        if port.host_port is not None
    }
    assert ("superset", "web") in published
    assert ("spark", "ui") not in published


def test_round_trip_from_disk(example: Project, tmp_path: Path) -> None:
    destination = tmp_path / "copy.yaml"
    destination.write_text(dump_project(example), encoding="utf-8")
    assert load_project(destination) == example
