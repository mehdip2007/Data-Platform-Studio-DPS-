"""Tests for ``dps serve``.

``uvicorn.run`` is replaced in every test. Nothing here binds a port: the point is what the CLI
decides before handing over - which store it resolved, what it warns about, and what it refuses -
not that uvicorn works.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
import uvicorn

from dps.cli.main import main
from dps.core.ports import InMemoryProjectRepository

if TYPE_CHECKING:
    from pathlib import Path


class Served:
    """What ``uvicorn.run`` was called with."""

    def __init__(self) -> None:
        self.called = False
        self.app: Any = None
        self.kwargs: dict[str, Any] = {}

    def __call__(self, app: Any, **kwargs: Any) -> None:
        self.called = True
        self.app = app
        self.kwargs = kwargs


@pytest.fixture
def served(monkeypatch: pytest.MonkeyPatch) -> Served:
    recorder = Served()
    monkeypatch.setattr(uvicorn, "run", recorder)
    return recorder


@pytest.fixture(autouse=True)
def _no_frontend_from_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    # The developer running the suite may have $DPS_FRONTEND_DIR set; no test here should see it
    # unless it sets it itself.
    monkeypatch.delenv("DPS_FRONTEND_DIR", raising=False)


@pytest.fixture
def built_wizard(tmp_path: Path) -> Path:
    (tmp_path / "index.html").write_text("<!doctype html><div id=root></div>")
    return tmp_path


@pytest.fixture
def repository() -> InMemoryProjectRepository:
    return InMemoryProjectRepository()


class TestServe:
    def test_it_serves_on_loopback_by_default(
        self, served: Served, repository: InMemoryProjectRepository
    ) -> None:
        assert main(["serve"], repository=repository) == 0
        assert served.called
        assert served.kwargs["host"] == "127.0.0.1"
        assert served.kwargs["port"] == 8000

    def test_host_and_port_are_honoured(
        self, served: Served, repository: InMemoryProjectRepository
    ) -> None:
        main(["serve", "--host", "0.0.0.0", "--port", "9001"], repository=repository)
        assert served.kwargs["host"] == "0.0.0.0"
        assert served.kwargs["port"] == 9001

    @pytest.mark.usefixtures("served")
    def test_a_public_bind_warns_that_nothing_is_authenticated(
        self,
        repository: InMemoryProjectRepository,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        main(["serve", "--host", "0.0.0.0"], repository=repository)
        assert "nothing in this API is authenticated" in capsys.readouterr().err

    @pytest.mark.usefixtures("served")
    def test_loopback_does_not_warn(
        self,
        repository: InMemoryProjectRepository,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        main(["serve"], repository=repository)
        assert "not authenticated" not in capsys.readouterr().err

    @pytest.mark.usefixtures("served")
    def test_it_reports_where_it_is_serving(
        self,
        repository: InMemoryProjectRepository,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        main(["serve", "--port", "9002"], repository=repository)
        out = capsys.readouterr().out
        assert "http://127.0.0.1:9002" in out
        assert "/docs" in out

    def test_the_injected_repository_reaches_the_app(
        self, served: Served, repository: InMemoryProjectRepository
    ) -> None:
        main(["serve"], repository=repository)
        assert served.app.state.repository is repository

    def test_no_database_url_refuses_to_start(
        self, served: Served, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # A server that starts and then 503s every persistence request would hide a configuration
        # mistake behind a running process.
        monkeypatch.delenv("DPS_DATABASE_URL", raising=False)
        assert main(["serve"]) == 1
        assert not served.called
        assert "no project store configured" in capsys.readouterr().err

    def test_a_synchronous_driver_url_is_refused(
        self, served: Served, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["serve", "--database-url", "postgresql://localhost/dps"]) == 1
        assert not served.called
        assert "names no async driver" in capsys.readouterr().err

    def test_reload_hands_uvicorn_an_import_string(
        self,
        served: Served,
        repository: InMemoryProjectRepository,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        # The reloader re-imports in a fresh process, so a constructed app would be discarded and
        # the injected store silently ignored. Said out loud rather than swallowed.
        assert main(["serve", "--reload"], repository=repository) == 0
        assert served.app == "dps.api:create_app"
        assert served.kwargs["reload"] is True
        assert "--reload" in capsys.readouterr().err


class TestServeFrontend:
    def test_without_frontend_only_the_api_is_served(
        self, served: Served, repository: InMemoryProjectRepository
    ) -> None:
        main(["serve"], repository=repository)
        assert not any(getattr(route, "path", "") == "/{path:path}" for route in served.app.routes)

    def test_frontend_flag_serves_the_bundle(
        self,
        served: Served,
        repository: InMemoryProjectRepository,
        built_wizard: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert main(["serve", "--frontend", str(built_wizard)], repository=repository) == 0
        assert any(getattr(route, "path", "") == "/{path:path}" for route in served.app.routes)
        assert "the Wizard is at http://127.0.0.1:8000/" in capsys.readouterr().out

    def test_the_environment_variable_is_honoured(
        self,
        served: Served,
        repository: InMemoryProjectRepository,
        built_wizard: Path,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setenv("DPS_FRONTEND_DIR", str(built_wizard))
        assert main(["serve"], repository=repository) == 0
        assert any(getattr(route, "path", "") == "/{path:path}" for route in served.app.routes)

    def test_a_directory_that_is_not_a_build_refuses_to_start(
        self,
        served: Served,
        repository: InMemoryProjectRepository,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert main(["serve", "--frontend", str(tmp_path)], repository=repository) == 1
        assert not served.called
        assert "make frontend-build" in capsys.readouterr().err

    def test_reload_and_frontend_do_not_combine(
        self,
        served: Served,
        repository: InMemoryProjectRepository,
        built_wizard: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        code = main(["serve", "--reload", "--frontend", str(built_wizard)], repository=repository)
        assert code == 2
        assert not served.called
        assert "pnpm dev" in capsys.readouterr().err
