"""One error shape, and the decisions encoded in it.

ADR-0013 promises that *every* non-2xx body has the same three keys. A promise like that is only
worth anything if something checks it, so these tests sweep the failure modes rather than picking
a representative one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from dps.api import create_app
from dps.core.ports import InMemoryProjectRepository
from tests.unit.api.conftest import a_project, document_of, empty_registry

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

EVERY_KEY = {"error", "message", "detail"}


class TestTheErrorBody:
    @pytest.mark.parametrize(
        ("method", "path", "payload", "status"),
        [
            ("get", "/v1/projects/nope", None, 404),
            ("get", "/v1/projects/nope/versions", None, 404),
            ("delete", "/v1/projects/nope", None, 404),
            ("get", "/v1/nowhere", None, 404),
            ("post", "/v1/validate", {"project": {"not": "a project"}}, 422),
            ("post", "/v1/validate", {}, 422),
            ("post", "/v1/projects", {"project": {"not": "a project"}}, 422),
        ],
    )
    def test_every_failure_has_the_same_shape(
        self,
        client: TestClient,
        method: str,
        path: str,
        payload: dict[str, object] | None,
        status: int,
    ) -> None:
        response = (
            getattr(client, method)(path, json=payload)
            if payload is not None
            else getattr(client, method)(path)
        )
        assert response.status_code == status
        body = response.json()
        assert set(body) == EVERY_KEY
        assert body["error"]
        assert body["message"]

    def test_a_wrong_method_is_not_a_stack_trace(self, client: TestClient) -> None:
        response = client.put("/v1/validate")
        assert response.status_code == 405
        assert response.json()["error"] == "method_not_allowed"


class TestMessagesSurviveTheBoundary:
    def test_the_core_message_is_forwarded_verbatim(self, client: TestClient) -> None:
        body = client.get("/v1/projects/analytics?version=9.9.9").json()
        # The sentence was written once, in dps.core.errors, for whoever hit the problem. The HTTP
        # layer forwards it rather than replacing it with "Not Found".
        assert "the author's own" in body["message"]
        assert "repository's counter" in body["message"]

    def test_detail_carries_structured_attributes(self, client: TestClient) -> None:
        body = client.get("/v1/projects/analytics/versions/7").json()
        assert body["detail"] == {"name": "analytics", "version_number": 7}

    def test_a_version_asked_of_an_unknown_project_still_reports_the_version(
        self, client: TestClient
    ) -> None:
        # Widening the miss to "no such project" would lose what the caller was looking for.
        body = client.get("/v1/projects/nope?version=1.2.3").json()
        assert body["detail"]["version"] == "1.2.3"
        assert body["detail"]["name"] == "nope"


class TestInvalidDocuments:
    def test_a_document_that_is_not_a_project_is_invalid_document(self, client: TestClient) -> None:
        body = client.post("/v1/validate", json={"project": {"nope": True}}).json()
        assert body["error"] == "invalid_document"

    def test_a_missing_project_key_explains_what_is_expected(self, client: TestClient) -> None:
        body = client.post("/v1/validate", json={"nothing": 1}).json()
        assert body["error"] == "invalid_document"
        assert "project" in body["message"]

    def test_a_pydantic_failure_is_json_serialisable(self, client: TestClient) -> None:
        # pydantic's error dicts can carry exception objects under `ctx`, which json cannot
        # render. If that ever leaks through, this request fails with a 500 instead of a 422.
        response = client.post("/v1/validate", json={"project": "not even an object"})
        assert response.status_code == 422
        assert response.json()["error"] == "invalid_document"

    def test_a_bad_document_on_save_does_not_store_anything(self, client: TestClient) -> None:
        client.post("/v1/projects", json={"project": {"nope": True}})
        assert client.get("/v1/projects").json() == {"projects": []}


class TestTheAppFactory:
    def test_an_injected_repository_is_used(self) -> None:
        from fastapi.testclient import TestClient as Client  # noqa: PLC0415

        repository = InMemoryProjectRepository()
        with Client(create_app(repository=repository, registry=empty_registry())) as client:
            client.post("/v1/projects", json={"project": document_of(a_project())})
            assert client.get("/v1/projects").json()["projects"][0]["name"] == "analytics"

    def test_the_openapi_schema_describes_every_route(self, client: TestClient) -> None:
        paths = client.get("/v1/openapi.json").json()["paths"]
        assert set(paths) == {
            "/v1/validate",
            "/v1/recommend",
            "/v1/recommend/apply",
            "/v1/generate",
            "/v1/projects",
            "/v1/projects/{name}",
            "/v1/projects/{name}/versions",
            "/v1/projects/{name}/versions/{version_number}",
            "/v1/technologies",
            "/v1/technologies/{technology}",
        }
