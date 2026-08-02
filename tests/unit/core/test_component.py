"""Tests for Component, and for the model-wide guarantees it inherits from DpsModel."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from dps.core.errors import DuplicateNameError
from dps.core.model import (
    Component,
    ExposureKind,
    ImmutableMapping,
    PortBinding,
    ResourceRequest,
    SecretRef,
    StackCategory,
    Volume,
)


class TestConstruction:
    def test_minimal_component(self) -> None:
        component = Component(id="postgres", technology="postgres", category=StackCategory.STORAGE)
        assert component.version is None
        assert component.settings == {}
        assert component.resources == ResourceRequest()
        assert component.volumes == ()

    def test_full_component(self) -> None:
        component = Component(
            id="postgres",
            technology="postgres",
            category=StackCategory.STORAGE,
            version="16",
            display_name="Primary Database",
            settings={"max_connections": 200},
            resources=ResourceRequest(cpu=2, memory_mb=4096, replicas=2),
            volumes=(Volume(name="data", mount_path="/var/lib/postgresql/data", size_gb=50),),
            ports=(PortBinding(name="sql", container_port=5432, host_port=5432),),
            secrets=(SecretRef(key="POSTGRES_PASSWORD"),),
            tags=("critical",),
        )
        assert component.label == "Primary Database"
        assert component.settings["max_connections"] == 200

    def test_label_falls_back_to_id(self) -> None:
        component = Component(id="kafka", technology="kafka", category=StackCategory.STREAMING)
        assert component.label == "kafka"

    def test_category_accepts_its_string_value(self) -> None:
        component = Component(id="kafka", technology="kafka", category="streaming")  # type: ignore[arg-type]
        assert component.category is StackCategory.STREAMING


class TestValidation:
    def test_rejects_invalid_id(self) -> None:
        with pytest.raises(ValidationError, match="String should match pattern"):
            Component(id="Postgres!", technology="postgres", category=StackCategory.STORAGE)

    def test_rejects_unknown_category(self) -> None:
        with pytest.raises(ValidationError):
            Component(id="x", technology="x", category="not-a-category")  # type: ignore[arg-type]

    def test_rejects_unknown_field(self) -> None:
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            Component(
                id="postgres",
                technology="postgres",
                category=StackCategory.STORAGE,
                databse="typo",  # type: ignore[call-arg]
            )

    def test_rejects_duplicate_volume_names(self) -> None:
        with pytest.raises(ValidationError, match="Duplicate volume name"):
            Component(
                id="postgres",
                technology="postgres",
                category=StackCategory.STORAGE,
                volumes=(
                    Volume(name="data", mount_path="/a"),
                    Volume(name="data", mount_path="/b"),
                ),
            )

    def test_rejects_duplicate_port_names(self) -> None:
        with pytest.raises(ValidationError, match="Duplicate port name"):
            Component(
                id="app",
                technology="app",
                category=StackCategory.PROCESSING,
                ports=(
                    PortBinding(name="http", container_port=80),
                    PortBinding(name="http", container_port=8080),
                ),
            )

    def test_rejects_duplicate_secret_keys(self) -> None:
        with pytest.raises(ValidationError, match="Duplicate secret name"):
            Component(
                id="app",
                technology="app",
                category=StackCategory.PROCESSING,
                secrets=(SecretRef(key="TOKEN"), SecretRef(key="TOKEN")),
            )

    def test_duplicate_error_explains_why(self) -> None:
        error = DuplicateNameError("volume", "data", "postgres")
        assert "must be unique" in str(error)
        assert error.kind == "volume"
        assert error.name == "data"
        assert error.owner == "postgres"

    def test_rejects_text_a_project_file_cannot_carry(self) -> None:
        with pytest.raises(ValidationError, match="cannot represent"):
            Component(
                id="app",
                technology="app",
                category=StackCategory.PROCESSING,
                description="line one\rline two",
            )

    def test_multi_line_descriptions_are_fine(self) -> None:
        component = Component(
            id="app",
            technology="app",
            category=StackCategory.PROCESSING,
            description="line one\nline two\twith a tab",
        )
        assert "\n" in component.description

    def test_settings_reject_unrepresentable_text(self) -> None:
        with pytest.raises(ValidationError, match="cannot represent"):
            Component(
                id="app",
                technology="app",
                category=StackCategory.PROCESSING,
                settings={"note": "bad\x7fvalue"},
            )

    def test_settings_reject_non_json_values(self) -> None:
        with pytest.raises(ValidationError):
            Component(
                id="app",
                technology="app",
                category=StackCategory.PROCESSING,
                settings={"handler": object()},  # type: ignore[dict-item]
            )


class TestImmutability:
    def test_attributes_cannot_be_assigned(self) -> None:
        component = Component(id="app", technology="app", category=StackCategory.PROCESSING)
        with pytest.raises(ValidationError, match="frozen"):
            component.id = "other"  # type: ignore[misc]

    def test_settings_are_deeply_immutable(self) -> None:
        component = Component(
            id="app",
            technology="app",
            category=StackCategory.PROCESSING,
            settings={"nested": {"list": [1, 2]}},
        )
        nested = component.settings["nested"]
        assert isinstance(nested, ImmutableMapping)
        assert isinstance(nested["list"], tuple)
        assert not hasattr(component.settings, "__setitem__")

    def test_components_are_hashable_value_objects(self) -> None:
        first = Component(
            id="app", technology="app", category=StackCategory.PROCESSING, settings={"a": 1}
        )
        second = Component(
            id="app", technology="app", category=StackCategory.PROCESSING, settings={"a": 1}
        )
        assert first == second
        assert hash(first) == hash(second)


class TestResourcesAndPorts:
    @pytest.mark.parametrize("port", [1, 65535])
    def test_accepts_boundary_ports(self, port: int) -> None:
        assert PortBinding(name="p", container_port=port).container_port == port

    @pytest.mark.parametrize("port", [0, 65536, -1])
    def test_rejects_out_of_range_ports(self, port: int) -> None:
        with pytest.raises(ValidationError):
            PortBinding(name="p", container_port=port)

    def test_port_defaults_to_internal_tcp(self) -> None:
        port = PortBinding(name="p", container_port=8080)
        assert port.exposure is ExposureKind.INTERNAL
        assert port.protocol == "tcp"
        assert port.host_port is None

    def test_rejects_unknown_protocol(self) -> None:
        with pytest.raises(ValidationError):
            PortBinding(name="p", container_port=80, protocol="sctp")  # type: ignore[arg-type]

    @pytest.mark.parametrize(
        "kwargs",
        [{"cpu": 0}, {"cpu": -1}, {"memory_mb": 0}, {"replicas": 0}],
    )
    def test_rejects_non_positive_resources(self, kwargs: dict[str, float]) -> None:
        with pytest.raises(ValidationError):
            ResourceRequest(**kwargs)  # type: ignore[arg-type]

    def test_unspecified_resources_are_none_not_zero(self) -> None:
        resources = ResourceRequest()
        assert resources.cpu is None
        assert resources.memory_mb is None
        assert resources.replicas == 1

    def test_volume_requires_a_mount_path(self) -> None:
        with pytest.raises(ValidationError):
            Volume(name="data", mount_path="")

    def test_secret_ref_carries_no_value_field(self) -> None:
        assert "value" not in SecretRef.model_fields
        assert "password" not in SecretRef.model_fields

    def test_secret_key_must_be_environment_variable_shaped(self) -> None:
        with pytest.raises(ValidationError):
            SecretRef(key="postgres_password")
