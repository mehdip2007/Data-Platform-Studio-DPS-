"""Tests for merging the engine-owned structural fields into a rendered fragment."""

from __future__ import annotations

from tests.unit.generation.builders import component, edge

from dps.core.model import ExposureKind, PortBinding, ResourceRequest, SecretRef, Volume
from dps.generation.compose import merge_structural_fields, named_volumes


class TestPorts:
    def test_a_host_bound_port_maps_host_to_container(self) -> None:
        c = component("db", ports=(PortBinding(name="pg", container_port=5432, host_port=5433),))
        service = merge_structural_fields({}, c, ())
        assert service["ports"] == ["5433:5432/tcp"]

    def test_a_port_with_no_host_binding_is_container_only(self) -> None:
        c = component(
            "db",
            ports=(
                PortBinding(
                    name="pg", container_port=5432, host_port=None, exposure=ExposureKind.INTERNAL
                ),
            ),
        )
        service = merge_structural_fields({}, c, ())
        assert service["ports"] == ["5432/tcp"]

    def test_no_ports_means_no_ports_key(self) -> None:
        assert "ports" not in merge_structural_fields({}, component("db"), ())


class TestVolumes:
    def test_a_persistent_volume_is_named_in_the_mount(self) -> None:
        c = component("db", volumes=(Volume(name="pgdata", mount_path="/var/lib/postgresql/data"),))
        service = merge_structural_fields({}, c, ())
        assert service["volumes"] == ["db-pgdata:/var/lib/postgresql/data"]
        assert named_volumes(c) == {"db-pgdata": {}}

    def test_a_non_persistent_volume_is_an_anonymous_mount(self) -> None:
        c = component(
            "db",
            volumes=(Volume(name="scratch", mount_path="/tmp/work", persistent=False),),
        )
        service = merge_structural_fields({}, c, ())
        assert service["volumes"] == ["/tmp/work"]
        assert named_volumes(c) == {}


class TestEnvironment:
    def test_a_secret_becomes_a_placeholder(self) -> None:
        c = component("db", secrets=(SecretRef(key="DB_PASSWORD"),))
        service = merge_structural_fields({}, c, ())
        assert service["environment"] == ["DB_PASSWORD=${DB_PASSWORD}"]

    def test_secrets_are_appended_not_replacing_the_plugin_s_own_environment(self) -> None:
        c = component("db", secrets=(SecretRef(key="DB_PASSWORD"),))
        service = merge_structural_fields({"environment": ["PGDATA=/data"]}, c, ())
        assert service["environment"] == ["PGDATA=/data", "DB_PASSWORD=${DB_PASSWORD}"]


class TestDeploy:
    def test_resource_limits_are_set_only_when_given(self) -> None:
        c = component("db", resources=ResourceRequest(cpu=2.0, memory_mb=512))
        service = merge_structural_fields({}, c, ())
        assert service["deploy"]["resources"]["limits"] == {"cpus": "2.0", "memory": "512M"}

    def test_no_resources_means_no_deploy_key(self) -> None:
        assert "deploy" not in merge_structural_fields({}, component("db"), ())

    def test_replicas_above_one_is_set(self) -> None:
        c = component("db", resources=ResourceRequest(replicas=3))
        service = merge_structural_fields({}, c, ())
        assert service["deploy"]["replicas"] == 3

    def test_a_single_replica_is_not_mentioned(self) -> None:
        c = component("db", resources=ResourceRequest(replicas=1))
        assert "deploy" not in merge_structural_fields({}, c, ())


class TestDependsOn:
    def test_every_outgoing_connection_s_target_is_a_dependency(self) -> None:
        c = component("app")
        connections = (edge("app", "db"), edge("app", "cache"))
        service = merge_structural_fields({}, c, connections)
        assert service["depends_on"] == ["cache", "db"]

    def test_no_outgoing_connections_means_no_depends_on_key(self) -> None:
        assert "depends_on" not in merge_structural_fields({}, component("app"), ())


class TestPluginOwnedFieldsSurvive:
    def test_image_and_command_from_the_fragment_pass_through_unchanged(self) -> None:
        fragment = {"image": "postgres:16", "command": ["postgres", "-c", "log_statement=all"]}
        service = merge_structural_fields(fragment, component("db"), ())
        assert service["image"] == "postgres:16"
        assert service["command"] == ["postgres", "-c", "log_statement=all"]
