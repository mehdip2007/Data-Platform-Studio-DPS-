"""``/healthz`` and ``/readyz`` (ADR-0022)."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from dps.api import create_app
from dps.core.ports import InMemoryProjectRepository
from tests.unit.api.conftest import empty_registry


class _BrokenStore(InMemoryProjectRepository):
    async def list_projects(self) -> tuple[()]:
        msg = "connection refused to db.internal:5432 password=hunter2"
        raise ConnectionError(msg)


def _client(**kwargs: object) -> TestClient:
    return TestClient(create_app(registry=empty_registry(), **kwargs))  # type: ignore[arg-type]


class TestHealthz:
    def test_answers_ok_without_a_store(self) -> None:
        response = _client(configure_repository=False).get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_answers_ok_even_when_the_store_is_broken(self) -> None:
        assert _client(repository=_BrokenStore()).get("/healthz").status_code == 200


class TestReadyz:
    def test_ready_when_the_store_answers(self) -> None:
        response = _client(repository=InMemoryProjectRepository()).get("/readyz")
        assert response.status_code == 200
        assert response.json() == {"status": "ready", "checks": {"database": "ok"}}

    def test_ready_with_no_store_configured(self) -> None:
        response = _client(configure_repository=False).get("/readyz")
        assert response.status_code == 200
        assert response.json()["checks"] == {"database": "not configured"}

    def test_not_ready_names_the_failure_and_leaks_nothing(self) -> None:
        response = _client(repository=_BrokenStore()).get("/readyz")
        assert response.status_code == 503
        assert response.json() == {
            "status": "not_ready",
            "checks": {"database": "ConnectionError"},
        }
        assert "hunter2" not in response.text


class TestPlacement:
    def test_not_in_the_openapi_schema(self) -> None:
        paths = _client(configure_repository=False).get("/v1/openapi.json").json()["paths"]
        assert "/healthz" not in paths
        assert "/readyz" not in paths

    def test_the_frontend_fallback_does_not_shadow_them(self, tmp_path: Path) -> None:
        (tmp_path / "index.html").write_text("<html>wizard</html>", encoding="utf-8")
        client = _client(configure_repository=False, frontend_dir=tmp_path)
        assert client.get("/healthz").json() == {"status": "ok"}
        assert client.get("/readyz").json()["status"] == "ready"
