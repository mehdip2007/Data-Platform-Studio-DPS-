"""Serving the built Wizard from the API's origin (ADR-0018).

The rules that matter: the API is never shadowed, nothing outside the bundle is served, client
routes fall back to ``index.html``, and the OpenAPI document does not change.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from fastapi.testclient import TestClient

from dps.api import create_app
from dps.api.frontend import FrontendNotBuiltError
from dps.core.ports import InMemoryProjectRepository
from tests.unit.api.conftest import empty_registry

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

INDEX = "<!doctype html><title>DPS Wizard</title><div id=root></div>"


@pytest.fixture
def bundle(tmp_path: Path) -> Path:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX)
    (dist / "assets" / "app.js").write_text("console.log('wizard')")
    (tmp_path / "secret.txt").write_text("outside the bundle")
    return dist


@pytest.fixture
def served(bundle: Path) -> Iterator[TestClient]:
    app = create_app(
        repository=InMemoryProjectRepository(), registry=empty_registry(), frontend_dir=bundle
    )
    with TestClient(app) as client:
        yield client


class TestServingTheBundle:
    def test_root_is_the_wizard(self, served: TestClient) -> None:
        response = served.get("/")
        assert response.status_code == 200
        assert "DPS Wizard" in response.text
        assert response.headers["content-type"].startswith("text/html")

    def test_a_file_in_the_bundle_is_served(self, served: TestClient) -> None:
        response = served.get("/assets/app.js")
        assert response.status_code == 200
        assert "wizard" in response.text

    def test_a_client_route_falls_back_to_index(self, served: TestClient) -> None:
        response = served.get("/wizard/review")
        assert response.status_code == 200
        assert "DPS Wizard" in response.text

    def test_a_path_escaping_the_bundle_is_not_served(self, served: TestClient) -> None:
        response = served.get("/..%2Fsecret.txt")
        assert "outside the bundle" not in response.text
        assert response.status_code == 404


class TestTheApiIsNeverShadowed:
    def test_api_routes_still_answer(self, served: TestClient) -> None:
        assert served.get("/v1/technologies").json() == {"technologies": []}

    def test_an_unknown_api_path_is_a_json_404(self, served: TestClient) -> None:
        response = served.get("/v1/no-such-endpoint")
        assert response.status_code == 404
        assert response.json()["error"] == "not_found"

    def test_the_bare_prefix_is_not_the_wizard(self, served: TestClient) -> None:
        response = served.get("/v1")
        assert response.status_code == 404
        assert response.headers["content-type"].startswith("application/json")

    def test_the_openapi_document_is_unchanged(self, served: TestClient) -> None:
        plain = create_app(registry=empty_registry(), configure_repository=False)
        assert served.get("/v1/openapi.json").json() == plain.openapi()


class TestStartup:
    def test_a_directory_without_index_html_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(FrontendNotBuiltError, match="make frontend-build"):
            create_app(registry=empty_registry(), configure_repository=False, frontend_dir=tmp_path)
