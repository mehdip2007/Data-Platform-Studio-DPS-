"""Liveness and readiness: whether the process is up, and whether it can do its job (ADR-0022).

Outside ``/v1`` and outside the OpenAPI schema: they describe the process, not the API's resources.
Neither returns anything about projects, plugins or configuration.

Readiness asks the store to list projects - the cheapest read the ``ProjectRepository`` port
already has - rather than adding a port method with one user. A server with no store configured is
ready: that is a supported configuration, and the persistence routes answer 503 on their own.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

__all__ = ["router"]

router = APIRouter(include_in_schema=False)


@router.get("/healthz")
def healthz() -> dict[str, str]:
    """The process is alive. Touches nothing else."""
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request) -> JSONResponse:
    """The process can serve: its project store, if one is configured, answers."""
    repository = request.app.state.repository
    if repository is None:
        return JSONResponse({"status": "ready", "checks": {"database": "not configured"}})
    try:
        await repository.list_projects()
    except Exception as exc:
        return JSONResponse(
            {"status": "not_ready", "checks": {"database": type(exc).__name__}},
            status_code=503,
        )
    return JSONResponse({"status": "ready", "checks": {"database": "ok"}})
