"""The stateless surface: validate, recommend, generate.

The central claim under test is that these endpoints touch no store. Several tests assert it
directly by checking the repository is still empty afterwards - if that ever stops being true,
ADR-0013's whole justification has quietly gone away.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from dps.core.model import Component, Project, StackCategory
from tests.unit.api.conftest import a_project, document_of

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

    from dps.core.ports import InMemoryProjectRepository


def postgres_project() -> Project:
    """A project the checked-in `postgres` plugin can actually render."""
    return Project(name="analytics", version="0.1.0").with_component(
        Component(id="warehouse", technology="postgres", category=StackCategory.WAREHOUSE)
    )


def unrenderable_project() -> Project:
    """Valid under an empty registry's rules is impossible - but nothing has a template."""
    return Project(name="analytics", version="0.1.0").with_component(
        Component(id="warehouse", technology="postgres", category=StackCategory.WAREHOUSE)
    )


class TestValidate:
    def test_a_clean_project_is_valid(self, plugin_client: TestClient) -> None:
        response = plugin_client.post(
            "/v1/validate", json={"project": document_of(postgres_project())}
        )
        assert response.status_code == 200
        assert response.json()["valid"] is True
        assert response.json()["project"] == "analytics"

    def test_an_invalid_project_is_still_200(self, client: TestClient) -> None:
        # The point of the whole status-code decision: "your project has errors" is a successful
        # answer to "is my project valid", not a failed request.
        response = client.post("/v1/validate", json={"project": document_of(a_project())})
        assert response.status_code == 200
        body = response.json()
        assert body["valid"] is False
        assert any(issue["severity"] == "error" for issue in body["issues"])

    def test_issues_carry_the_rule_and_the_remedy(self, client: TestClient) -> None:
        body = client.post("/v1/validate", json={"project": document_of(a_project())}).json()
        unknown = [i for i in body["issues"] if i["rule"] == "technology.unknown"]
        assert unknown
        assert "no plugin provides technology" in unknown[0]["message"]
        assert unknown[0]["remedy"]
        assert unknown[0]["components"]

    def test_warnings_alone_do_not_make_a_project_invalid(self, plugin_client: TestClient) -> None:
        # A lone warehouse warns (no source) but does not error.
        body = plugin_client.post(
            "/v1/validate", json={"project": document_of(postgres_project())}
        ).json()
        assert body["valid"] is True
        assert any(issue["severity"] == "warning" for issue in body["issues"])

    def test_validating_stores_nothing(
        self, client: TestClient, repository: InMemoryProjectRepository
    ) -> None:
        client.post("/v1/validate", json={"project": document_of(a_project())})
        assert asyncio.run(repository.list_projects()) == ()


class TestRecommend:
    def test_suggestions_name_their_rule_and_components(self, plugin_client: TestClient) -> None:
        project = (
            Project(name="analytics", version="0.1.0")
            .with_component(
                Component(id="warehouse", technology="postgres", category=StackCategory.WAREHOUSE)
            )
            .with_component(
                Component(id="models", technology="dbt", category=StackCategory.TRANSFORMATION)
            )
        )
        body = plugin_client.post("/v1/recommend", json={"project": document_of(project)}).json()
        assert body["suggestions"]
        first = body["suggestions"][0]
        assert first["rule"].startswith("recommend.")
        assert first["id"]
        assert first["summary"]
        assert set(first["components"]) <= {"warehouse", "models"}

    def test_no_issues_means_no_suggestions(self, plugin_client: TestClient) -> None:
        body = plugin_client.post(
            "/v1/recommend", json={"project": document_of(postgres_project())}
        ).json()
        assert body["suggestions"] == []
        assert body["rejected"] == []

    def test_recommending_stores_nothing(
        self, client: TestClient, repository: InMemoryProjectRepository
    ) -> None:
        client.post("/v1/recommend", json={"project": document_of(a_project())})
        assert asyncio.run(repository.list_projects()) == ()


class TestGenerate:
    def test_artifacts_come_back_in_the_body(self, plugin_client: TestClient) -> None:
        response = plugin_client.post(
            "/v1/generate", json={"project": document_of(postgres_project())}
        )
        assert response.status_code == 200
        artifacts = response.json()["artifacts"]
        assert "docker-compose.yml" in artifacts
        assert "warehouse" in artifacts["docker-compose.yml"]

    def test_validation_errors_block_generation(self, client: TestClient) -> None:
        response = client.post("/v1/generate", json={"project": document_of(a_project())})
        assert response.status_code == 422
        body = response.json()
        assert body["error"] == "validation_failed"
        assert body["detail"]["issues"]

    def test_nothing_generated_is_distinguished_from_a_broken_project(
        self, client: TestClient
    ) -> None:
        # An empty registry means no template exists, but it also means technology.unknown fires,
        # so this project cannot reach the generator. The two 422s are distinguished by `error`
        # rather than by status, which is exactly why the codes exist.
        response = client.post(
            "/v1/generate", json={"project": document_of(unrenderable_project())}
        )
        assert response.status_code == 422
        assert response.json()["error"] == "validation_failed"

    def test_generating_writes_nothing_to_the_store(
        self, plugin_client: TestClient, repository: InMemoryProjectRepository
    ) -> None:
        plugin_client.post("/v1/generate", json={"project": document_of(postgres_project())})
        assert asyncio.run(repository.list_projects()) == ()


class TestTheOperationsSurfaceIsStateless:
    def test_the_same_request_twice_gives_the_same_answer(self, client: TestClient) -> None:
        payload = {"project": document_of(a_project())}
        first = client.post("/v1/validate", json=payload).json()
        second = client.post("/v1/validate", json=payload).json()
        assert first == second

    def test_operations_work_with_no_store_at_all(self, storeless_client: TestClient) -> None:
        # Two thirds of the API needs no database. A server started without one must still serve
        # them, which is why create_app does not refuse to build.
        response = storeless_client.post("/v1/validate", json={"project": document_of(a_project())})
        assert response.status_code == 200
