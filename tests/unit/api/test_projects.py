"""The persistence surface.

Two claims run through these tests. Saving does not validate - work in progress is exactly what
someone wants to store. And a document that comes out can go straight back in, because there is
one definition of a project and the API is a consumer of it, not a second author.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

from dps.core.model import Component, StackCategory
from tests.unit.api.conftest import a_project, document_of

if TYPE_CHECKING:
    from fastapi.testclient import TestClient

    from dps.core.ports import InMemoryProjectRepository


def save(client: TestClient, project: object = None, **kwargs: object) -> dict[str, object]:
    """POST a project and return the response body."""
    document = document_of(project) if project is not None else document_of(a_project(**kwargs))  # type: ignore[arg-type]
    response = client.post("/v1/projects", json={"project": document})
    assert response.status_code == 201, response.text
    body: dict[str, object] = response.json()
    return body


class TestSave:
    def test_the_first_save_is_201_and_version_number_one(self, client: TestClient) -> None:
        body = save(client)
        assert body["version_number"] == 1
        assert body["name"] == "analytics"
        assert body["version"] == "0.1.0"

    def test_saving_appends(self, client: TestClient) -> None:
        assert save(client)["version_number"] == 1
        assert save(client)["version_number"] == 2
        assert save(client)["version_number"] == 3

    def test_the_author_version_need_not_change_between_saves(self, client: TestClient) -> None:
        first, second = save(client), save(client)
        assert first["version"] == second["version"] == "0.1.0"
        assert first["version_number"] != second["version_number"]

    def test_the_timestamp_is_utc_to_the_second(self, client: TestClient) -> None:
        created = save(client)["created_at"]
        assert isinstance(created, str)
        assert created.endswith("Z")

    def test_saving_does_not_validate(self, client: TestClient) -> None:
        # `client` has an empty registry, so this project is full of technology.unknown errors.
        # It saves anyway: an architecture mid-design is exactly what someone wants to store.
        assert (
            client.post("/v1/validate", json={"project": document_of(a_project())}).json()["valid"]
            is False
        )
        assert save(client)["version_number"] == 1


class TestListing:
    def test_an_empty_store_is_200_and_empty(self, client: TestClient) -> None:
        response = client.get("/v1/projects")
        assert response.status_code == 200
        assert response.json() == {"projects": []}

    def test_a_listing_summarises_each_project(self, client: TestClient) -> None:
        save(client)
        save(client)
        save(client, a_project(name="other"))
        projects = client.get("/v1/projects").json()["projects"]
        assert [p["name"] for p in projects] == ["analytics", "other"]
        assert projects[0]["version_count"] == 2
        assert projects[0]["latest_version"] == "0.1.0"

    def test_versions_are_newest_first(self, client: TestClient) -> None:
        save(client, a_project(version="0.1.0"))
        save(client, a_project(version="0.2.0"))
        body = client.get("/v1/projects/analytics/versions").json()
        assert body["name"] == "analytics"
        assert [v["version_number"] for v in body["versions"]] == [2, 1]
        assert [v["version"] for v in body["versions"]] == ["0.2.0", "0.1.0"]

    def test_versions_of_an_unknown_project_is_404(self, client: TestClient) -> None:
        assert client.get("/v1/projects/nope/versions").status_code == 404


# `project_to_document` excludes defaults, and "0.1.0" is `Project.version`'s default - so a
# project carrying it has no `version` key in its document at all. Every test below that reads the
# version back out of a document therefore uses a non-default one.


class TestLoad:
    def test_loading_returns_the_newest(self, client: TestClient) -> None:
        save(client, a_project(version="1.0.0"))
        save(client, a_project(version="2.0.0"))
        document = client.get("/v1/projects/analytics").json()["project"]
        assert document["version"] == "2.0.0"

    def test_a_version_string_resolves_to_the_newest_match(self, client: TestClient) -> None:
        save(client, a_project(version="1.0.0"))
        save(client, a_project(version="2.0.0"))
        # Same version string as version 1, but distinguishable content - which is the only way to
        # tell "newest match" from "oldest match" apart when the string itself cannot.
        third = a_project(version="1.0.0").with_component(
            Component(id="warehouse", technology="clickhouse", category=StackCategory.WAREHOUSE)
        )
        save(client, third)

        document = client.get("/v1/projects/analytics?version=1.0.0").json()["project"]
        assert document["version"] == "1.0.0"
        assert [c["id"] for c in document["components"]] == ["minio", "spark", "warehouse"]

    def test_a_version_number_is_the_exact_address(self, client: TestClient) -> None:
        save(client, a_project(version="1.0.0"))
        save(client, a_project(version="2.0.0"))
        document = client.get("/v1/projects/analytics/versions/1").json()["project"]
        assert document["version"] == "1.0.0"

    def test_an_unknown_project_is_404(self, client: TestClient) -> None:
        response = client.get("/v1/projects/nope")
        assert response.status_code == 404
        assert response.json()["error"] == "project_not_found"

    def test_an_unknown_version_number_is_404_and_says_so(self, client: TestClient) -> None:
        save(client)
        body = client.get("/v1/projects/analytics/versions/99").json()
        assert body["detail"]["version_number"] == 99
        assert "contiguous from 1" in body["message"]

    def test_an_unknown_version_string_reports_the_version(self, client: TestClient) -> None:
        save(client)
        body = client.get("/v1/projects/analytics?version=9.9.9").json()
        assert body["detail"]["version"] == "9.9.9"


class TestRoundTrip:
    def test_what_comes_out_can_go_straight_back_in(self, client: TestClient) -> None:
        original = save(client)
        document = client.get("/v1/projects/analytics").json()["project"]

        again = client.post("/v1/projects", json={"project": document})
        assert again.status_code == 201
        assert again.json()["version"] == original["version"]

        assert client.get("/v1/projects/analytics/versions/2").json()["project"] == document

    def test_canvas_layout_in_metadata_comes_back_unchanged(self, client: TestClient) -> None:
        """ADR-0019: the server stores the Canvas's layout block and never reads or rewrites it."""
        document = document_of(a_project())
        layout = {"version": 1, "positions": {"warehouse": {"x": 240.5, "y": -80}}}
        document["metadata"] = {"owner": "data-team", "canvas": layout}

        assert client.post("/v1/projects", json={"project": document}).status_code == 201
        loaded = client.get("/v1/projects/analytics").json()["project"]
        assert loaded["metadata"] == {"owner": "data-team", "canvas": layout}

        report = client.post("/v1/validate", json={"project": document}).json()
        assert all("metadata" not in issue["path"] for issue in report["issues"])

    def test_rollback_is_load_then_save(self, client: TestClient) -> None:
        save(client, a_project(version="1.0.0"))
        save(client, a_project(version="2.0.0"))

        old = client.get("/v1/projects/analytics/versions/1").json()["project"]
        client.post("/v1/projects", json={"project": old})

        # Reverting appended rather than destroyed: the newest is the old content, and the
        # version it replaced is still there.
        assert client.get("/v1/projects/analytics").json()["project"]["version"] == "1.0.0"
        assert len(client.get("/v1/projects/analytics/versions").json()["versions"]) == 3
        assert client.get("/v1/projects/analytics/versions/2").json()["project"]["version"] == (
            "2.0.0"
        )


class TestDelete:
    def test_delete_is_204_and_removes_every_version(
        self, client: TestClient, repository: InMemoryProjectRepository
    ) -> None:
        save(client)
        save(client)
        assert client.delete("/v1/projects/analytics").status_code == 204
        assert asyncio.run(repository.list_projects()) == ()

    def test_deleting_an_unknown_project_is_404(self, client: TestClient) -> None:
        assert client.delete("/v1/projects/nope").status_code == 404


class TestWithoutAStore:
    def test_every_persistence_route_is_503(self, storeless_client: TestClient) -> None:
        for method, path in [
            ("get", "/v1/projects"),
            ("get", "/v1/projects/analytics"),
            ("get", "/v1/projects/analytics/versions"),
            ("get", "/v1/projects/analytics/versions/1"),
            ("delete", "/v1/projects/analytics"),
        ]:
            response = getattr(storeless_client, method)(path)
            assert response.status_code == 503, f"{method} {path}"
            assert response.json()["error"] == "database_unavailable"

    def test_the_503_explains_what_to_configure(self, storeless_client: TestClient) -> None:
        body = storeless_client.get("/v1/projects").json()
        assert "DPS_DATABASE_URL" in body["message"]
        assert "/v1/validate" in body["message"]


class TestOptimisticConcurrency:
    """`If-Match` on save, and the 409 that closes the lost-edit path (ADR-0016)."""

    def test_a_save_returns_an_etag_for_the_version_it_wrote(self, client: TestClient) -> None:
        response = client.post("/v1/projects", json={"project": document_of(a_project())})
        assert response.headers["ETag"] == '"1"'

    def test_a_load_returns_the_etag_of_the_version_it_returned(self, client: TestClient) -> None:
        save(client)
        save(client)
        assert client.get("/v1/projects/analytics").headers["ETag"] == '"2"'
        assert client.get("/v1/projects/analytics/versions/1").headers["ETag"] == '"1"'

    def test_the_etag_matches_the_document_that_came_with_it(self, client: TestClient) -> None:
        # The whole point of resolving the version number before loading: a client that saves
        # with this ETag must have been editing exactly this document.
        save(client, a_project(version="1.0.0"))
        save(client, a_project(version="2.0.0"))
        response = client.get("/v1/projects/analytics?version=1.0.0")
        assert response.headers["ETag"] == '"1"'
        assert response.json()["project"]["version"] == "1.0.0"

    def test_saving_without_if_match_still_appends(self, client: TestClient) -> None:
        # M6 behaviour is the default. A client that has never heard of ADR-0016 keeps working.
        save(client)
        save(client)
        assert save(client)["version_number"] == 3

    def test_a_matching_if_match_appends(self, client: TestClient) -> None:
        save(client)
        response = client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": '"1"'},
        )
        assert response.status_code == 201
        assert response.json()["version_number"] == 2

    def test_a_stale_if_match_is_409_and_names_the_version_to_load(
        self, client: TestClient
    ) -> None:
        save(client)
        save(client)

        response = client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": '"1"'},
        )
        assert response.status_code == 409
        body = response.json()
        assert body["error"] == "version_conflict"
        assert body["detail"] == {"name": "analytics", "expected": 1, "actual": 2}
        assert "Load version 2" in body["message"]

    def test_a_refused_save_stores_nothing(self, client: TestClient) -> None:
        save(client)
        client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": '"99"'},
        )
        assert len(client.get("/v1/projects/analytics/versions").json()["versions"]) == 1

    def test_if_match_zero_means_must_not_exist_yet(self, client: TestClient) -> None:
        created = client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": '"0"'},
        )
        assert created.status_code == 201

        again = client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": '"0"'},
        )
        assert again.status_code == 409

    def test_the_etag_round_trips_from_load_to_save(self, client: TestClient) -> None:
        # The workflow a client actually performs, with no string handling of its own.
        save(client)
        loaded = client.get("/v1/projects/analytics")
        response = client.post(
            "/v1/projects",
            json=loaded.json(),
            headers={"If-Match": loaded.headers["ETag"]},
        )
        assert response.status_code == 201

    def test_an_unquoted_tag_is_accepted(self, client: TestClient) -> None:
        save(client)
        response = client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": "1"},
        )
        assert response.status_code == 201

    def test_a_weak_tag_is_refused_rather_than_compared_weakly(self, client: TestClient) -> None:
        save(client)
        response = client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": 'W/"1"'},
        )
        assert response.status_code == 400
        assert response.json()["error"] == "invalid_if_match"
        assert "weak" in response.json()["message"]

    def test_a_malformed_tag_is_refused_not_ignored(self, client: TestClient) -> None:
        # Ignoring it would silently drop the protection the client asked for - it would look
        # like it worked, which is the worst available outcome.
        save(client)
        response = client.post(
            "/v1/projects",
            json={"project": document_of(a_project())},
            headers={"If-Match": "not-a-number"},
        )
        assert response.status_code == 400
        assert response.json()["error"] == "invalid_if_match"
        assert len(client.get("/v1/projects/analytics/versions").json()["versions"]) == 1
