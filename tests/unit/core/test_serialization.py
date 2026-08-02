"""Tests for the project codec and the generated JSON Schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from dps.core.errors import ProjectDecodeError
from dps.core.model import (
    SCHEMA_VERSION,
    Component,
    Environment,
    EnvironmentKind,
    PortBinding,
    Project,
    ResourceRequest,
    SecretRef,
    StackCategory,
    Volume,
)
from dps.core.serialization import (
    SCHEMA_ID,
    dump_project,
    dump_project_json,
    load_project,
    load_project_text,
    project_from_document,
    project_json_schema,
    project_to_document,
    render_project_json_schema,
    save_project,
    write_json_schema,
)


@pytest.fixture
def rich_project() -> Project:
    """A project exercising every field the codec has to handle."""
    return Project(
        name="lakehouse",
        display_name="Lakehouse",
        description="Round-trip fixture",
        version="1.2.3",
        components=(
            Component(
                id="minio",
                technology="minio",
                category=StackCategory.STORAGE,
                version="RELEASE.2024-01-01",
                settings={"buckets": ["raw", "curated"], "tls": False, "retries": 3},
                resources=ResourceRequest(cpu=1.5, memory_mb=2048, replicas=2),
                volumes=(Volume(name="data", mount_path="/data", size_gb=100),),
                ports=(PortBinding(name="s3", container_port=9000, host_port=9000),),
                secrets=(SecretRef(key="MINIO_ROOT_PASSWORD", description="Admin password"),),
                tags=("critical",),
            ),
            Component(id="spark", technology="spark", category=StackCategory.PROCESSING),
        ),
        environments=(
            Environment(name="local", kind=EnvironmentKind.LOCAL, variables={"LOG_LEVEL": "debug"}),
        ),
        metadata={"owner": "data-platform"},
    )


class TestDocumentShape:
    def test_schema_version_is_always_written_first(self, rich_project: Project) -> None:
        document = project_to_document(rich_project)
        assert next(iter(document)) == "schema_version"
        assert document["schema_version"] == SCHEMA_VERSION

    def test_defaults_are_omitted_for_readable_diffs(self, rich_project: Project) -> None:
        document = project_to_document(rich_project)
        spark = document["components"][1]
        assert spark == {"id": "spark", "technology": "spark", "category": "processing"}

    def test_none_values_are_omitted(self) -> None:
        project = Project(name="demo").with_component(
            Component(id="a", technology="a", category=StackCategory.STORAGE)
        )
        assert "version" not in project_to_document(project)["components"][0]

    def test_enums_become_plain_strings(self, rich_project: Project) -> None:
        document = project_to_document(rich_project)
        assert document["components"][0]["category"] == "storage"
        assert document["environments"][0]["kind"] == "local"

    def test_settings_become_plain_builtins(self, rich_project: Project) -> None:
        settings = project_to_document(rich_project)["components"][0]["settings"]
        assert settings["buckets"] == ["raw", "curated"]
        assert isinstance(settings, dict)

    def test_document_is_json_serializable(self, rich_project: Project) -> None:
        json.dumps(project_to_document(rich_project))


class TestRoundTrip:
    def test_yaml_round_trip(self, rich_project: Project) -> None:
        assert load_project_text(dump_project(rich_project)) == rich_project

    def test_json_round_trip(self, rich_project: Project) -> None:
        assert load_project_text(dump_project_json(rich_project)) == rich_project

    def test_dump_is_byte_stable(self, rich_project: Project) -> None:
        first = dump_project(rich_project)
        assert dump_project(load_project_text(first)) == first

    def test_compact_json(self, rich_project: Project) -> None:
        compact = dump_project_json(rich_project, indent=0)
        assert "\n" not in compact
        assert load_project_text(compact) == rich_project

    def test_empty_project_round_trip(self) -> None:
        project = Project(name="empty")
        assert load_project_text(dump_project(project)) == project

    def test_yaml_output_is_block_style_and_ordered(self, rich_project: Project) -> None:
        lines = dump_project(rich_project).splitlines()
        assert lines[0] == f"schema_version: {SCHEMA_VERSION}"
        assert lines[1] == "name: lakehouse"
        assert not any(line.strip().startswith("{") for line in lines)


class TestFiles:
    def test_save_and_load_yaml(self, rich_project: Project, tmp_path: Path) -> None:
        path = tmp_path / "dps.project.yaml"
        save_project(rich_project, path)
        assert load_project(path) == rich_project

    def test_save_and_load_json(self, rich_project: Project, tmp_path: Path) -> None:
        path = tmp_path / "dps.project.json"
        save_project(rich_project, path)
        assert json.loads(path.read_text())["name"] == "lakehouse"
        assert load_project(path) == rich_project

    def test_save_accepts_a_string_path(self, rich_project: Project, tmp_path: Path) -> None:
        path = tmp_path / "p.yaml"
        save_project(rich_project, str(path))
        assert load_project(str(path)) == rich_project

    def test_missing_file_raises_oserror(self, tmp_path: Path) -> None:
        with pytest.raises(OSError, match="No such file"):
            load_project(tmp_path / "absent.yaml")


class TestDecodeFailures:
    def test_malformed_yaml(self) -> None:
        with pytest.raises(ProjectDecodeError, match="malformed YAML/JSON"):
            load_project_text("name: [unclosed")

    @pytest.mark.parametrize("text", ["- a\n- b\n", "just a string\n", "42\n", ""])
    def test_non_mapping_documents(self, text: str) -> None:
        with pytest.raises(ProjectDecodeError, match="expected a mapping"):
            load_project_text(text)

    def test_decode_error_explains_the_expected_shape(self) -> None:
        with pytest.raises(ProjectDecodeError, match="must be a YAML or JSON mapping"):
            project_from_document([1, 2])

    def test_well_formed_but_invalid_project(self) -> None:
        with pytest.raises(ValidationError):
            load_project_text("name: 'Not A Slug'\n")

    def test_unknown_key_is_rejected_not_ignored(self) -> None:
        with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
            load_project_text("name: demo\ncomponnets: []\n")


class TestJsonSchema:
    def test_schema_describes_a_project(self) -> None:
        schema = project_json_schema()
        assert schema["$id"] == SCHEMA_ID
        assert schema["title"] == "Data Platform Studio project"
        assert "name" in schema["properties"]
        assert "components" in schema["properties"]

    def test_settings_are_an_open_object(self) -> None:
        definitions = project_json_schema()["$defs"]
        assert definitions["Component"]["properties"]["settings"]["type"] == "object"

    def test_render_is_deterministic(self) -> None:
        assert render_project_json_schema() == render_project_json_schema()
        assert render_project_json_schema().endswith("\n")

    def test_rendered_schema_is_valid_json(self) -> None:
        assert json.loads(render_project_json_schema())["$id"] == SCHEMA_ID

    def test_write_reports_whether_it_changed(self, tmp_path: Path) -> None:
        path = tmp_path / "nested" / "schema.json"
        assert write_json_schema(path) is True
        assert write_json_schema(path) is False
        path.write_text("{}", encoding="utf-8")
        assert write_json_schema(path) is True

    def test_committed_schema_matches_the_model(self) -> None:
        committed = Path(__file__).resolve().parents[3] / "docs/reference/project-model.schema.json"
        assert committed.read_text(encoding="utf-8") == render_project_json_schema(), (
            "Run: uv run python scripts/generate_schema.py"
        )


class TestYamlInterop:
    def test_hand_written_yaml_loads(self) -> None:
        project = load_project_text(
            """
            schema_version: 1
            name: hand-written
            components:
              - id: postgres
                technology: postgres
                category: storage
                version: "16"
            """
        )
        assert project.component("postgres").version == "16"

    def test_absent_schema_version_defaults_to_the_earliest(self) -> None:
        project = load_project_text("name: no-version\n")
        assert project.schema_version == SCHEMA_VERSION

    def test_dump_is_loadable_by_a_plain_yaml_parser(self, rich_project: Project) -> None:
        assert yaml.safe_load(dump_project(rich_project))["name"] == "lakehouse"
