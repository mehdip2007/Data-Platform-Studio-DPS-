"""How a failure becomes a response.

Every non-2xx body in this API has one shape, so a client writes one error path. ``message`` is
the message the underlying :class:`~dps.core.errors.DpsError` already carried: errors in this
system are written to explain what went wrong *and why it is a problem*, and that standard was set
for humans, not for Python callers. Replacing it with "Not Found" at the HTTP boundary would throw
away the most useful thing the core produces.

Route handlers therefore catch nothing. They let an error propagate to the handlers installed
here. A ``try``/``except`` in six routes is six chances to forget it in the seventh, and a
forgotten one is a 500 with a stack trace - a worse answer and an information leak at once.

See ADR-0013.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

# SQLAlchemy's connection failures are caught here rather than at the port, which is a small leak
# of the persistence technology into the HTTP layer. The clean fix is a StoreUnavailableError on
# the ProjectRepository port, so every implementation reports an unreachable store the same way;
# that is recorded in docs/api/future-work.md rather than done here, because it changes a port and
# the port belongs to the core.
from sqlalchemy.exc import InterfaceError, OperationalError
from starlette.exceptions import HTTPException as StarletteHTTPException

from dps.core.errors import DpsError, ProjectNotFoundError, VersionConflictError

if TYPE_CHECKING:
    from fastapi import FastAPI, Request

__all__ = ["ApiError", "ErrorBody", "install_error_handlers"]


class ErrorBody(BaseModel):
    """The body of every non-2xx response.

    Attributes:
        error: A stable machine-readable code. Branch on this, not on the message.
        message: What went wrong and why it is a problem, in the words the core used.
        detail: The originating error's structured attributes, so a client can branch on data
            rather than parse prose.
    """

    error: str
    message: str
    detail: dict[str, Any] = Field(default_factory=dict)


class ApiError(Exception):
    """A failure this layer decided on, rather than one it caught.

    Used where the HTTP answer is a judgement the API makes and no core error exists to carry it -
    a body that is not a project, a generation request blocked by validation errors, a store that
    cannot be reached.

    Attributes:
        status_code: The HTTP status to return.
        error: The stable code for :attr:`ErrorBody.error`.
        message: The human-readable explanation.
        detail: Structured attributes for :attr:`ErrorBody.detail`.
    """

    def __init__(
        self,
        status_code: int,
        error: str,
        message: str,
        detail: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.error = error
        self.message = message
        self.detail: dict[str, Any] = detail or {}


def _body(status_code: int, error: str, message: str, detail: dict[str, Any]) -> JSONResponse:
    """Render the one error shape."""
    return JSONResponse(
        status_code=status_code,
        content=ErrorBody(error=error, message=message, detail=detail).model_dump(),
    )


async def _handle_api_error(_request: Request, exc: Exception) -> JSONResponse:
    """Render an error this layer raised deliberately."""
    error = cast("ApiError", exc)
    return _body(error.status_code, error.error, error.message, error.detail)


async def _handle_project_not_found(_request: Request, exc: Exception) -> JSONResponse:
    """404, carrying which address was asked for.

    The three attributes are reported as given: a version asked of an unknown project still
    reports the version, because widening the miss to "no such project" loses what the caller was
    actually looking for.
    """
    error = cast("ProjectNotFoundError", exc)
    detail: dict[str, Any] = {"name": error.name}
    if error.version is not None:
        detail["version"] = error.version
    if error.version_number is not None:
        detail["version_number"] = error.version_number
    return _body(404, "project_not_found", str(error), detail)


async def _handle_version_conflict(_request: Request, exc: Exception) -> JSONResponse:
    """409: the project moved while the caller was editing.

    409 rather than 412, which is the letter of the spec for a failed ``If-Match``. The state that
    failed is the resource's version, which is what 409 describes, and the client's recovery is a
    merge rather than a retry. ``detail.actual`` is what makes that recovery possible - it names
    the version to load (ADR-0016).
    """
    error = cast("VersionConflictError", exc)
    return _body(
        409,
        "version_conflict",
        str(error),
        {"name": error.name, "expected": error.expected, "actual": error.actual},
    )


async def _handle_store_unavailable(_request: Request, exc: Exception) -> JSONResponse:
    """503: the request was fine, the server is not.

    Deliberately not a 500. The client did nothing wrong and retrying may well work, which is
    exactly the distinction 503 exists to draw.
    """
    return _body(
        503,
        "database_unavailable",
        "The project store cannot be reached, so this request cannot be served. The request "
        "itself was well formed; retrying once the database is reachable should succeed.",
        {"cause": type(exc).__name__},
    )


async def _handle_request_validation(_request: Request, exc: Exception) -> JSONResponse:
    """A body that is not shaped like a request at all.

    Reported as ``invalid_document`` and not in FastAPI's own format, so there is genuinely one
    error shape rather than one shape plus whatever the framework does.
    """
    error = cast("RequestValidationError", exc)
    return _body(
        422,
        "invalid_document",
        "The request body could not be read. Operations and saves take a project document under "
        'a "project" key - the JSON form of dps.project.yaml, described by '
        "docs/reference/project-model.schema.json.",
        {"errors": _jsonable(error.errors())},
    )


async def _handle_dps_error(_request: Request, exc: Exception) -> JSONResponse:
    """A core error with no more specific handler.

    Nothing in the routes is expected to reach this, which is why it is a 500 rather than a 4xx:
    if it fires, the API has failed to classify something, not the caller. The message is still
    forwarded, because a DPS error explains itself and a blank 500 does not.
    """
    return _body(500, "internal_error", str(exc), {"cause": type(exc).__name__})


_HTTP_ERROR_CODES = {404: "not_found", 405: "method_not_allowed"}


async def _handle_http_exception(_request: Request, exc: Exception) -> JSONResponse:
    """Starlette's own errors - an unknown path, a wrong method - in this API's shape."""
    error = cast("StarletteHTTPException", exc)
    return _body(
        error.status_code,
        _HTTP_ERROR_CODES.get(error.status_code, "http_error"),
        str(error.detail),
        {},
    )


def _jsonable(errors: object) -> list[dict[str, Any]]:
    """Strip pydantic's ``ctx`` payloads, which can hold exception objects JSON cannot render."""
    out: list[dict[str, Any]] = []
    for raw in cast("list[dict[str, Any]]", errors):
        out.append({k: v for k, v in raw.items() if k != "ctx"})
    return out


def install_error_handlers(app: FastAPI) -> None:
    """Register every handler on ``app``.

    Resolution is by the exception's MRO, not by the order of these calls: Starlette walks
    ``type(exc).__mro__`` and takes the first registered match. That is what makes
    ``ProjectNotFoundError`` - which is both a ``DpsError`` and a ``LookupError`` - reach its own
    handler rather than the general one, without depending on the order below.
    """
    app.add_exception_handler(ApiError, _handle_api_error)
    app.add_exception_handler(ProjectNotFoundError, _handle_project_not_found)
    app.add_exception_handler(VersionConflictError, _handle_version_conflict)
    app.add_exception_handler(OperationalError, _handle_store_unavailable)
    app.add_exception_handler(InterfaceError, _handle_store_unavailable)
    app.add_exception_handler(RequestValidationError, _handle_request_validation)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(DpsError, _handle_dps_error)
