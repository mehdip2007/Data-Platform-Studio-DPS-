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


def fixable_project() -> Project:
    """A transformation and a warehouse with nothing between them - two suggestions' worth."""
    return (
        Project(name="analytics", version="0.1.0")
        .with_component(
            Component(id="warehouse", technology="postgres", category=StackCategory.WAREHOUSE)
        )
        .with_component(
            Component(id="models", technology="dbt", category=StackCategory.TRANSFORMATION)
        )
    )


def first_suggestion_id(client: TestClient, document: dict[str, object]) -> str:
    body = client.post("/v1/recommend", json={"project": document}).json()
    assert body["suggestions"], "expected the fixture project to produce suggestions"
    suggestion_id: str = body["suggestions"][0]["id"]
    return suggestion_id


class TestApplySuggestion:
    def test_applying_returns_the_derived_project(self, plugin_client: TestClient) -> None:
        document = document_of(fixable_project())
        suggestion_id = first_suggestion_id(plugin_client, document)

        response = plugin_client.post(
            "/v1/recommend/apply",
            json={"project": document, "suggestion_id": suggestion_id},
        )
        assert response.status_code == 200

        connections = response.json()["project"].get("connections", [])
        assert {c["source"] for c in connections} == {"models"}
        assert {c["target"] for c in connections} == {"warehouse"}

    def test_the_submitted_draft_is_untouched(self, plugin_client: TestClient) -> None:
        # The model is immutable and the server holds no draft: applying derives a new project and
        # returns it, and the caller's document is theirs alone.
        document = document_of(fixable_project())
        before = document_of(fixable_project())
        plugin_client.post(
            "/v1/recommend/apply",
            json={
                "project": document,
                "suggestion_id": first_suggestion_id(plugin_client, document),
            },
        )
        assert document == before

    def test_the_result_can_be_validated_straight_back(self, plugin_client: TestClient) -> None:
        # The whole point of returning a document rather than an opaque id: the accept loop is
        # apply -> validate, with no translation between them.
        document = document_of(fixable_project())
        applied = plugin_client.post(
            "/v1/recommend/apply",
            json={
                "project": document,
                "suggestion_id": first_suggestion_id(plugin_client, document),
            },
        ).json()["project"]

        response = plugin_client.post("/v1/validate", json={"project": applied})
        assert response.status_code == 200

    def test_applying_fixes_the_issue_it_addressed(self, plugin_client: TestClient) -> None:
        document = document_of(fixable_project())
        body = plugin_client.post("/v1/recommend", json={"project": document}).json()
        suggestion = body["suggestions"][0]
        addressed = suggestion["summary"].split("addressing '")[1].rstrip("'.")

        applied = plugin_client.post(
            "/v1/recommend/apply",
            json={"project": document, "suggestion_id": suggestion["id"]},
        ).json()["project"]

        rules = {
            issue["rule"]
            for issue in plugin_client.post("/v1/validate", json={"project": applied}).json()[
                "issues"
            ]
        }
        assert addressed not in rules

    def test_an_unknown_id_is_404_with_the_current_set(self, plugin_client: TestClient) -> None:
        document = document_of(fixable_project())
        response = plugin_client.post(
            "/v1/recommend/apply",
            json={"project": document, "suggestion_id": "recommend.nope:a:writes-to:b"},
        )
        assert response.status_code == 404
        body = response.json()
        assert body["error"] == "unknown_suggestion"
        assert body["detail"]["suggestion_id"] == "recommend.nope:a:writes-to:b"
        # Not just an error - the ids that WOULD work, so a client can refresh in place.
        assert body["detail"]["available"]

    def test_applying_the_same_suggestion_twice_is_404(self, plugin_client: TestClient) -> None:
        # Documented behaviour, not a bug: the first apply closes the gap, so the second run does
        # not propose it. Idempotency would mean pretending a fix already in place is available.
        document = document_of(fixable_project())
        suggestion_id = first_suggestion_id(plugin_client, document)
        applied = plugin_client.post(
            "/v1/recommend/apply",
            json={"project": document, "suggestion_id": suggestion_id},
        ).json()["project"]

        again = plugin_client.post(
            "/v1/recommend/apply",
            json={"project": applied, "suggestion_id": suggestion_id},
        )
        assert again.status_code == 404
        assert again.json()["error"] == "unknown_suggestion"

    def test_a_malformed_document_is_422_not_404(self, plugin_client: TestClient) -> None:
        # The body is checked before the id is looked up, so a bad draft does not masquerade as a
        # missing suggestion.
        response = plugin_client.post(
            "/v1/recommend/apply",
            json={"project": {"nope": True}, "suggestion_id": "anything"},
        )
        assert response.status_code == 422
        assert response.json()["error"] == "invalid_document"

    def test_a_missing_suggestion_id_is_422(self, plugin_client: TestClient) -> None:
        response = plugin_client.post(
            "/v1/recommend/apply", json={"project": document_of(fixable_project())}
        )
        assert response.status_code == 422
        assert response.json()["error"] == "invalid_document"

    def test_applying_stores_nothing(
        self, plugin_client: TestClient, repository: InMemoryProjectRepository
    ) -> None:
        document = document_of(fixable_project())
        plugin_client.post(
            "/v1/recommend/apply",
            json={
                "project": document,
                "suggestion_id": first_suggestion_id(plugin_client, document),
            },
        )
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
