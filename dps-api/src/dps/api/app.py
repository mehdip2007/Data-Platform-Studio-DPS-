"""The composition root: the one place that knows how to build a working system from the parts.

Plugin discovery runs here. The engines are constructed from the resulting registry here. The
repository is built from ``$DPS_DATABASE_URL`` here. Route handlers receive finished objects and
do no wiring of their own, which is what makes ``create_app(repository=..., registry=...)`` a
complete substitution.

The CLI is the other composition root. The two are peers and neither imports the other; they
differ where a server and a command genuinely differ - chiefly that discovery here runs once, at
startup, rather than once per invocation.

See ADR-0001 and ADR-0013.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import FastAPI

from dps.api.errors import install_error_handlers
from dps.api.frontend import mount_frontend
from dps.api.routes import health, operations, projects, technologies
from dps.backend import SqlAlchemyProjectRepository, create_engine, database_url
from dps.generation import Generator
from dps.plugin_sdk.registry import Registry
from dps.recommendation import Recommender
from dps.validation import Validator

if TYPE_CHECKING:
    from pathlib import Path

    from dps.core.ports import ProjectRepository

__all__ = ["API_PREFIX", "create_app"]

API_PREFIX = "/v1"

_DESCRIPTION = """\
Two surfaces that do not know about each other.

**Operations** - `/v1/validate`, `/v1/recommend`, `/v1/generate` - take a project **in the request
body** and store nothing. They are pure functions of what was submitted, which is what lets a
client ask about a draft that has never been saved.

**Persistence** - `/v1/projects/...` - saves, lists and loads versions. It does not validate.

A project on the wire is always the canonical document: the JSON form of `dps.project.yaml`,
described by `docs/reference/project-model.schema.json`. There is no API-specific project type, so
a document saved by the CLI is readable here with no translation.

Every non-2xx response has the same body: `error`, `message`, `detail`.

**Technologies** - `/v1/technologies` - what is installed on this server, and each technology's
settings schema, for rendering a form. Read-only.

**Nothing is authenticated.** Every endpoint is open, including `DELETE`.
"""


def _default_repository() -> ProjectRepository | None:
    """Build the store from the environment, or return ``None`` if none is configured.

    ``None`` rather than an exception, deliberately: a server whose database is unreachable still
    starts, still serves the operations endpoints, and returns 503 only from the routes that
    genuinely need a store. Two thirds of this API needs no database, and refusing to start would
    take those endpoints down along with it.
    """
    url = database_url()
    if url is None:
        return None
    return SqlAlchemyProjectRepository(create_engine(url))


def create_app(
    *,
    repository: ProjectRepository | None = None,
    registry: Registry | None = None,
    configure_repository: bool = True,
    frontend_dir: Path | None = None,
) -> FastAPI:
    """Build the application.

    Args:
        repository: The project store. Passing one replaces the dependency outright, so no
            database URL is read and no connection is attempted - which is how the endpoint tests
            run against ``InMemoryProjectRepository``.
        registry: The plugin registry, bypassing discovery. The same injection seam
            ``main(argv, registry=...)`` gives the CLI.
        configure_repository: Set ``False`` to start with no store even when ``$DPS_DATABASE_URL``
            is set. Exists so a test can exercise the 503 path without unsetting a variable that
            the rest of the suite may be relying on.
        frontend_dir: A built Wizard (``frontend/dist``) to serve from the same origin, for every
            path the API does not own. ``None`` serves the API only (ADR-0018).

    Returns:
        A configured application. Nothing is connected yet: building the engine opens no
        connection, so a database that is down does not prevent startup.

    Raises:
        FrontendNotBuiltError: When ``frontend_dir`` is given but holds no ``index.html``.
    """
    app = FastAPI(
        title="Data Platform Studio",
        version="0.2.0",
        description=_DESCRIPTION,
        openapi_url=f"{API_PREFIX}/openapi.json",
    )

    resolved_registry = registry if registry is not None else Registry()
    app.state.registry = resolved_registry
    # The technology routes see the registry only through these two core ports, so no manifest
    # field can reach the wire (ADR-0017).
    app.state.catalog = resolved_registry
    app.state.settings_schemas = resolved_registry

    # Built once, not per request: the engines are stateless and cheap to hold, and rebuilding
    # them would mean re-reading every plugin's rules on every call.
    validator = Validator(
        catalog=resolved_registry,
        settings=resolved_registry,
        component_rules=resolved_registry,
    )
    app.state.validator = validator
    # The same validator instance the /v1/validate route uses. The recommender verifies each
    # suggestion by applying it and re-validating (ADR-0010), and verifying against a differently
    # configured validator than the one that reported the issues would let /v1/recommend offer a
    # fix that /v1/validate then rejects.
    app.state.recommender = Recommender(catalog=resolved_registry, validator=validator)
    app.state.generator = Generator(templates=resolved_registry)

    if repository is not None:
        app.state.repository = repository
    elif configure_repository:
        app.state.repository = _default_repository()
    else:
        app.state.repository = None

    install_error_handlers(app)
    app.include_router(operations.router, prefix=API_PREFIX)
    app.include_router(projects.router, prefix=API_PREFIX)
    app.include_router(technologies.router, prefix=API_PREFIX)
    # Before the frontend fallback, so index.html never shadows them (ADR-0022).
    app.include_router(health.router)
    # Last: its route matches every path, and Starlette matches in registration order.
    if frontend_dir is not None:
        mount_frontend(app, frontend_dir, api_prefix=API_PREFIX)
    return app
