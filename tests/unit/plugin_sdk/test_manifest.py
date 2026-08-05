"""Tests for plugin manifest loading and validation."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from dps.core.model.enums import StackCategory
from dps.core.ports.technology_catalog import DeploymentProfile
from dps.plugin_sdk.errors import (
    IncompatiblePluginError,
    InvalidManifestError,
    ManifestPathEscapeError,
    UnknownCategoryError,
)
from dps.plugin_sdk.manifest import load_manifest


def _write_plugin(tmp_path: Path, name: str, yaml_body: str) -> Path:
    """Create a plugin directory with a plugin.yaml and return its path."""
    plugin_dir = tmp_path / name
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "plugin.yaml").write_text(yaml_body, encoding="utf-8")
    return plugin_dir


class TestValidManifest:
    def test_minimal_manifest_loads(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "postgres",
            "name: postgres\nversion: '0.1'\nmanifest_version: 1\ncategory: storage\n",
        )
        manifest = load_manifest(plugin_dir)
        assert manifest.name == "postgres"
        assert manifest.version == "0.1"
        assert manifest.manifest_version == 1
        assert manifest.category is StackCategory.STORAGE
        assert manifest.profile is None
        assert manifest.requires_dps is None
        assert manifest.python_module is None
        assert manifest.templates == {}

    def test_full_manifest_loads(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "clickhouse",
            (
                "name: clickhouse\n"
                "version: '0.2'\n"
                "manifest_version: 1\n"
                "category: warehouse\n"
                "profile: olap\n"
                "requires_dps: '>=0.1'\n"
                "python_module: dps_plugin_clickhouse.rules\n"
                "settings_schema: schemas/settings.json\n"
                "templates:\n"
                "  docker-compose: templates/docker-compose.j2\n"
            ),
        )
        (plugin_dir / "schemas").mkdir()
        (plugin_dir / "schemas" / "settings.json").write_text(
            '{"type": "object"}', encoding="utf-8"
        )
        (plugin_dir / "templates").mkdir()
        (plugin_dir / "templates" / "docker-compose.j2").write_text("x", encoding="utf-8")

        manifest = load_manifest(plugin_dir)
        assert manifest.profile is DeploymentProfile.OLAP
        assert manifest.requires_dps == ">=0.1"
        assert manifest.python_module == "dps_plugin_clickhouse.rules"
        assert manifest.settings_schema_path == "schemas/settings.json"
        assert manifest.templates == {"docker-compose": "templates/docker-compose.j2"}

    def test_inline_settings_schema(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "simple",
            (
                "name: simple\n"
                "version: '0.1'\n"
                "manifest_version: 1\n"
                "category: storage\n"
                "settings_schema:\n"
                "  type: object\n"
                "  properties:\n"
                "    port:\n"
                "      type: integer\n"
            ),
        )
        manifest = load_manifest(plugin_dir)
        assert manifest.settings_schema_inline is not None
        assert manifest.settings_schema_inline["type"] == "object"
        assert manifest.settings_schema_path is None
        assert manifest.has_settings_schema


class TestUnknownProfileIsNoHint:
    """ADR-0006: profile is an open enum - unknown slugs warn and map to no-hint."""

    def test_unknown_profile_is_treated_as_none(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "futuristic",
            (
                "name: futuristic\n"
                "version: '0.1'\n"
                "manifest_version: 1\n"
                "category: storage\n"
                "profile: quantum\n"
            ),
        )
        manifest = load_manifest(plugin_dir)
        assert manifest.profile is None


class TestInvalidManifest:
    def test_missing_plugin_yaml(self, tmp_path: Path) -> None:
        plugin_dir = tmp_path / "empty"
        plugin_dir.mkdir()
        with pytest.raises(InvalidManifestError, match=r"plugin\.yaml is missing"):
            load_manifest(plugin_dir)

    def test_invalid_yaml(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(tmp_path, "broken", "name: [unterminated\n")
        with pytest.raises(InvalidManifestError, match="not valid YAML"):
            load_manifest(plugin_dir)

    def test_top_level_must_be_mapping(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(tmp_path, "list", "- item\n")
        with pytest.raises(InvalidManifestError, match="mapping at the top level"):
            load_manifest(plugin_dir)

    @pytest.mark.parametrize("field", ["name", "version", "manifest_version", "category"])
    def test_missing_required_field(self, tmp_path: Path, field: str) -> None:
        full = {
            "name": "postgres",
            "version": "0.1",
            "manifest_version": 1,
            "category": "storage",
        }
        del full[field]

        plugin_dir = _write_plugin(tmp_path, "missing", yaml.safe_dump(full))
        with pytest.raises(InvalidManifestError, match=f"{field!r} is required"):
            load_manifest(plugin_dir)

    def test_unsupported_manifest_version(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "future",
            "name: future\nversion: '0.1'\nmanifest_version: 99\ncategory: storage\n",
        )
        with pytest.raises(InvalidManifestError, match="unsupported manifest_version"):
            load_manifest(plugin_dir)

    def test_unknown_category_is_rejected_strictly(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "bad",
            "name: bad\nversion: '0.1'\nmanifest_version: 1\ncategory: not-a-category\n",
        )
        with pytest.raises(UnknownCategoryError, match="not a legal StackCategory"):
            load_manifest(plugin_dir)


class TestPathConfinement:
    """ADR-0006: path-referenced fields must resolve inside the plugin directory."""

    def test_settings_schema_path_traversal_rejected(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "escape",
            (
                "name: escape\n"
                "version: '0.1'\n"
                "manifest_version: 1\n"
                "category: storage\n"
                "settings_schema: ../../../etc/passwd\n"
            ),
        )
        with pytest.raises(ManifestPathEscapeError):
            load_manifest(plugin_dir)

    def test_absolute_path_rejected(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "abs",
            (
                "name: abs\n"
                "version: '0.1'\n"
                "manifest_version: 1\n"
                "category: storage\n"
                "settings_schema: /etc/passwd\n"
            ),
        )
        with pytest.raises(ManifestPathEscapeError, match="must be relative"):
            load_manifest(plugin_dir)

    def test_template_path_traversal_rejected(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "tmpl",
            (
                "name: tmpl\n"
                "version: '0.1'\n"
                "manifest_version: 1\n"
                "category: storage\n"
                "templates:\n"
                "  docker-compose: ../../escape.j2\n"
            ),
        )
        with pytest.raises(ManifestPathEscapeError, match=r"templates\.docker-compose"):
            load_manifest(plugin_dir)

    def test_valid_relative_path_accepted(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "ok",
            (
                "name: ok\n"
                "version: '0.1'\n"
                "manifest_version: 1\n"
                "category: storage\n"
                "settings_schema: schemas/settings.json\n"
            ),
        )
        (plugin_dir / "schemas").mkdir()
        (plugin_dir / "schemas" / "settings.json").write_text("{}", encoding="utf-8")
        manifest = load_manifest(plugin_dir)
        assert manifest.settings_schema_path == "schemas/settings.json"


class TestRequiresDps:
    """The forward-compatibility floor from ADR-0006, enforced rather than merely recorded."""

    def test_satisfied_floor_loads(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "ok",
            "name: ok\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "requires_dps: '>=0.1'\n",
        )
        assert load_manifest(plugin_dir).requires_dps == ">=0.1"

    def test_unsatisfied_floor_is_refused(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "future",
            "name: future\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "requires_dps: '>=99.0'\n",
        )
        with pytest.raises(IncompatiblePluginError) as caught:
            load_manifest(plugin_dir)
        assert caught.value.requires_dps == ">=99.0"
        assert "Upgrade DPS" in str(caught.value)

    def test_range_specifiers_work(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "narrow",
            "name: narrow\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "requires_dps: '>=0.1,<0.2'\n",
        )
        with pytest.raises(IncompatiblePluginError):
            load_manifest(plugin_dir)

    def test_nonsense_specifier_is_a_manifest_error(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "bad",
            "name: bad\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "requires_dps: 'newest please'\n",
        )
        with pytest.raises(InvalidManifestError, match="PEP 440"):
            load_manifest(plugin_dir)

    def test_absent_floor_means_no_constraint(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path, "free", "name: free\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
        )
        assert load_manifest(plugin_dir).requires_dps is None

    def test_a_malformed_manifest_is_reported_before_the_version_floor(
        self, tmp_path: Path
    ) -> None:
        """An author on the wrong DPS version still deserves to hear about their typo."""
        plugin_dir = _write_plugin(
            tmp_path,
            "both",
            "name: both\nversion: '1'\nmanifest_version: 1\ncategory: teleportation\n"
            "requires_dps: '>=99.0'\n",
        )
        with pytest.raises(UnknownCategoryError):
            load_manifest(plugin_dir)


class TestProfileIsAnOpenEnum:
    def test_known_profile_is_parsed_and_kept(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path,
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\nprofile: oltp\n",
        )
        manifest = load_manifest(plugin_dir)
        assert manifest.profile is DeploymentProfile.OLTP
        assert manifest.profile_raw == "oltp"
        assert not manifest.has_unknown_profile

    def test_unknown_profile_is_retained_for_reporting(self, tmp_path: Path) -> None:
        """Discarding the slug here would make `dps plugins lint` impossible to build."""
        plugin_dir = _write_plugin(
            tmp_path,
            "vec",
            "name: vec\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "profile: vector-search\n",
        )
        manifest = load_manifest(plugin_dir)
        assert manifest.profile is None
        assert manifest.profile_raw == "vector-search"
        assert manifest.has_unknown_profile

    def test_absent_profile_is_not_an_unknown_profile(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path, "pg", "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
        )
        manifest = load_manifest(plugin_dir)
        assert manifest.profile_raw is None
        assert not manifest.has_unknown_profile


class TestResolvePath:
    """Confinement is re-checked at read time, not trusted from parse time."""

    def test_resolves_inside_the_plugin(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path, "pg", "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
        )
        resolved = load_manifest(plugin_dir).resolve_path(
            "schemas/settings.json", "settings_schema"
        )
        assert resolved == (plugin_dir / "schemas" / "settings.json").resolve()

    def test_rejects_a_path_that_escapes(self, tmp_path: Path) -> None:
        plugin_dir = _write_plugin(
            tmp_path, "pg", "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
        )
        with pytest.raises(ManifestPathEscapeError):
            load_manifest(plugin_dir).resolve_path("../../etc/passwd", "settings_schema")

    def test_rejects_a_symlink_created_after_parsing(self, tmp_path: Path) -> None:
        outside = tmp_path / "outside.txt"
        outside.write_text("secret", encoding="utf-8")
        plugin_dir = _write_plugin(
            tmp_path / "root",
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n",
        )
        manifest = load_manifest(plugin_dir)
        (plugin_dir / "link.json").symlink_to(outside)
        with pytest.raises(ManifestPathEscapeError):
            manifest.resolve_path("link.json", "settings_schema")
