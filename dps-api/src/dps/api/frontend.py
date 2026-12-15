"""Serving the built Wizard from the API's own origin - opt-in, and never in front of the API.

``vite build`` produces static files; without this they have no server, and the Vite dev proxy
that keeps the API free of CORS does not exist in production. Serving the bundle from the same
origin as ``/v1`` keeps the browser same-origin in production exactly as the proxy does in
development (ADR-0014, ADR-0018).

Three rules, each tested:

* A path under the API prefix is never answered with the Wizard. An unknown ``/v1`` path stays the
  API's JSON 404 - a client that mistypes an endpoint must not get a web page and a 200.
* A file is served only if it resolves inside the bundle directory. Anything that escapes it is a
  404, the same discipline manifest paths follow.
* Any other path that is not a file is ``index.html``, so the Wizard's client-side routes
  (``/wizard/review``) survive a reload and can be linked to.

The route is excluded from the OpenAPI schema: it is not API, and the committed ``openapi.json``
must not depend on whether a bundle was configured.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from fastapi.responses import FileResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from dps.core.errors import DpsError

if TYPE_CHECKING:
    from fastapi import FastAPI

__all__ = ["FrontendNotBuiltError", "mount_frontend"]


class FrontendNotBuiltError(DpsError, ValueError):
    """The directory given to serve the Wizard from is not a Wizard build."""

    def __init__(self, directory: Path) -> None:
        self.directory = directory
        super().__init__(
            f"{directory} has no index.html, so it is not a built Wizard and there would be "
            f"nothing to serve at '/'. Run `make frontend-build` (or `pnpm build` in frontend/) "
            f"and point --frontend at frontend/dist."
        )


def mount_frontend(app: FastAPI, directory: Path, *, api_prefix: str) -> None:
    """Serve the bundle in ``directory`` for every path the API does not own.

    Must be called after every API router is included: Starlette matches routes in registration
    order, and this route matches everything.

    Raises:
        FrontendNotBuiltError: When ``directory`` has no ``index.html``. Refusing at startup beats a
            server that starts and answers 404 at '/', which looks like a broken Wizard rather
            than a missing build.
    """
    root = directory.resolve()
    index = root / "index.html"
    if not index.is_file():
        raise FrontendNotBuiltError(directory)

    reserved = api_prefix.strip("/")

    @app.get("/{path:path}", include_in_schema=False)
    def serve_frontend(path: str) -> FileResponse:
        if path == reserved or path.startswith(f"{reserved}/"):
            raise StarletteHTTPException(404, f"No API endpoint at /{path}.")

        candidate = (root / path).resolve()
        if not candidate.is_relative_to(root):
            raise StarletteHTTPException(404, "Not Found")
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)
