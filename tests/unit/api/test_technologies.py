"""The technology catalog: what is installed, and each technology's settings schema (ADR-0017).

The claim that matters most is negative: nothing from a plugin manifest beyond the core's
``TechnologyProfile`` projection and the settings schema reaches the wire.
"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi.testclient import TestClient

from dps.api import create_app
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import FilesystemSource

if TYPE_CHECKING:
    from dps.core.ports import InMemoryProjectRepository


def _schemaless_client(tmp_path: Path) -> TestClient:
    plugin = tmp_path / "plain"
    plugin.mkdir()
    (plugin / "plugin.yaml").write_text(
        'name: plain\nversion: "0.1.0"\nmanifest_version: 1\ncategory: scheduling\n'
    )
    registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
    return TestClient(create_app(registry=registry, configure_repository=False))


class TestListTechnologies:
    def test_it_lists_the_installed_technologies_sorted(self, plugin_client: TestClient) -> None:
        response = plugin_client.get("/v1/technologies")
        assert response.status_code == 200
        names = [entry["technology"] for entry in response.json()["technologies"]]
        assert names == sorted(names)
        assert {"dbt", "postgres"} <= set(names)

    def test_an_entry_is_the_profile_and_whether_a_schema_exists(
        self, plugin_client: TestClient
    ) -> None:
        listing = plugin_client.get("/v1/technologies").json()["technologies"]
        entries = {entry["technology"]: entry for entry in listing}
        assert entries["postgres"] == {
            "technology": "postgres",
            "category": "storage",
            "profile": "oltp",
            "has_settings_schema": True,
        }
        assert entries["dbt"]["category"] == "transformation"

    def test_no_plugins_is_an_empty_list_not_an_error(self, client: TestClient) -> None:
        response = client.get("/v1/technologies")
        assert response.status_code == 200
        assert response.json() == {"technologies": []}

    def test_it_touches_no_store(
        self, plugin_client: TestClient, repository: InMemoryProjectRepository
    ) -> None:
        plugin_client.get("/v1/technologies")
        plugin_client.get("/v1/technologies/postgres")
        assert asyncio.run(repository.list_projects()) == ()


class TestGetTechnology:
    def test_it_returns_the_settings_schema_as_shipped(self, plugin_client: TestClient) -> None:
        response = plugin_client.get("/v1/technologies/postgres")
        assert response.status_code == 200
        body = response.json()
        shipped = Path("plugins/postgres/schemas/settings.json").read_text()
        assert body["settings_schema"] == json.loads(shipped)
        assert body["category"] == "storage"
        assert body["profile"] == "oltp"

    def test_no_manifest_field_crosses_the_wire(self, plugin_client: TestClient) -> None:
        body = plugin_client.get("/v1/technologies/postgres").json()
        assert set(body) == {"technology", "category", "profile", "settings_schema"}
        assert "templates" not in json.dumps(body)

    def test_an_unknown_technology_is_a_404_listing_what_is_installed(
        self, plugin_client: TestClient
    ) -> None:
        response = plugin_client.get("/v1/technologies/clickhouse")
        assert response.status_code == 404
        body = response.json()
        assert body["error"] == "unknown_technology"
        assert "clickhouse" in body["message"]
        assert body["detail"]["technology"] == "clickhouse"
        assert {"dbt", "postgres"} <= set(body["detail"]["available"])


class TestATechnologyWithoutASchema:
    def test_it_is_listed_with_no_schema(self, tmp_path: Path) -> None:
        with _schemaless_client(tmp_path) as client:
            listing = client.get("/v1/technologies").json()["technologies"]
            assert listing == [
                {
                    "technology": "plain",
                    "category": "scheduling",
                    "profile": None,
                    "has_settings_schema": False,
                }
            ]
            detail = client.get("/v1/technologies/plain").json()
            assert detail["settings_schema"] is None
