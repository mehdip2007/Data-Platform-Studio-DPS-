"""What a route handler is given, and where it comes from.

Nothing here builds anything. The composition root (:mod:`dps.api.app`) constructs the registry,
the engines and the repository once at startup and puts them on ``app.state``; these functions
hand them to handlers. That split is what makes ``create_app(repository=..., registry=...)`` a
complete substitution rather than a partial one.

Why once, and not per request: plugin discovery walks the filesystem, and an engine owns a
connection pool. Doing either per request would be a syscall storm on every keystroke of every
connected client, or a standard way to exhaust a database. The cost is that a plugin installed
while the server runs is invisible until it restarts - the right trade for a server, and the wrong
one for a CLI, which is why the two composition roots differ rather than sharing one.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Request

from dps.api.errors import ApiError
from dps.api.schemas import ApplyRequest, ProjectRequest
from dps.core.errors import DpsError

# Runtime imports, not TYPE_CHECKING ones: FastAPI resolves an endpoint's annotations when the
# route is registered, so every name inside an Annotated[...] alias below has to exist then.
from dps.core.model import Project
from dps.core.ports import ProjectRepository, SettingsSchemaResolver, TechnologyCatalog
from dps.core.serialization import project_from_document
from dps.generation import Generator
from dps.recommendation import Recommender
from dps.validation import Validator

__all__ = [
    "ApplyBody",
    "ApplyCommand",
    "CatalogDep",
    "ExpectedVersion",
    "GeneratorDep",
    "ProjectBody",
    "RecommenderDep",
    "RepositoryDep",
    "SettingsSchemasDep",
    "ValidatorDep",
]


def _project_or_422(document: dict[str, Any]) -> Project:
    """Decode a submitted document, or fail with a 422.

    Raises:
        ApiError: 422, when the document is not a project. ``DpsError`` covers decode and schema
            problems; ``ValueError`` covers the ``ValidationError`` pydantic raises for a document
            that parses but is not a valid model.
    """
    try:
        return project_from_document(document)
    except (DpsError, ValueError) as exc:
        raise ApiError(
            422,
            "invalid_document",
            f"The submitted document is not a valid project:\n{exc}",
            {"cause": type(exc).__name__},
        ) from exc


def project_from_body(body: ProjectRequest) -> Project:
    """Turn the submitted document into a ``Project``, or fail with a 422.

    This is a dependency rather than a call inside each handler so that handlers genuinely catch
    nothing: the one place a malformed document is caught is here, and a route that forgets to
    handle it cannot exist.
    """
    return _project_or_422(body.project)


@dataclass(frozen=True, slots=True)
class ApplyCommand:
    """A decoded ``POST /v1/recommend/apply`` body.

    Two values rather than one, so the route can stay a dependency away from catching anything.

    Attributes:
        project: The draft to apply the suggestion to. The server holds none of its own.
        suggestion_id: Which suggestion to apply, resolved against a set the server recomputes
            from ``project`` - never trusted as a capability (ADR-0015).
    """

    project: Project
    suggestion_id: str


def apply_from_body(body: ApplyRequest) -> ApplyCommand:
    """Decode an apply request, or fail with a 422."""
    return ApplyCommand(
        project=_project_or_422(body.project),
        suggestion_id=body.suggestion_id,
    )


def expected_version(request: Request) -> int | None:
    """Read ``If-Match`` as the version number a save expects to be newest.

    ``None`` when the header is absent, which means "append unconditionally" - the M6 behaviour,
    kept as the default so every existing caller and the single-user CLI still work (ADR-0016).

    The entity tag is the ``version_number`` as a quoted string: ``If-Match: "3"``. ``"0"`` means
    "this project must not exist yet". Quotes are optional here because clients get this wrong
    constantly and a lenient read costs nothing; ``W/`` weak tags are rejected, because a weak
    comparison is exactly the wrong semantics for a write precondition.

    Raises:
        ApiError: 400, on a header that is not a version number. Ignoring a malformed ``If-Match``
            would silently drop the protection the client asked for, which is the worst available
            outcome - it would look like it worked.
    """
    raw = request.headers.get("if-match")
    if raw is None:
        return None

    tag = raw.strip()
    if tag.startswith("W/"):
        raise ApiError(
            400,
            "invalid_if_match",
            f"If-Match {raw!r} is a weak entity tag. A weak comparison cannot guard a write: it "
            f"is allowed to match versions that differ. Send the version number as a strong tag, "
            f'e.g. If-Match: "3".',
            {"if_match": raw},
        )

    tag = tag.strip('"')
    if not tag.isdigit():
        raise ApiError(
            400,
            "invalid_if_match",
            f"If-Match {raw!r} is not a version number. The entity tag for a project is its "
            f'version_number - the counter from GET /v1/projects/{{name}}/versions - e.g. "3". '
            f'Use "0" to require that the project does not exist yet.',
            {"if_match": raw},
        )
    return int(tag)


def get_repository(request: Request) -> ProjectRepository:
    """The project store.

    Raises:
        ApiError: 503, when the server started without a database. That is a supported state on
            purpose - two thirds of this API needs no store, so refusing to start would take
            ``/v1/validate`` down with the database.
    """
    repository: ProjectRepository | None = request.app.state.repository
    if repository is None:
        raise ApiError(
            503,
            "database_unavailable",
            "This server has no project store configured, so it cannot save or load projects. "
            "Set $DPS_DATABASE_URL, or pass --database-url, and restart it. The operations "
            "endpoints (/v1/validate, /v1/recommend, /v1/generate) need no store and still work.",
        )
    return repository


def get_validator(request: Request) -> Validator:
    """The validator, built once at startup from the discovered plugins."""
    validator: Validator = request.app.state.validator
    return validator


def get_recommender(request: Request) -> Recommender:
    """The recommender, built once at startup from the discovered plugins."""
    recommender: Recommender = request.app.state.recommender
    return recommender


def get_generator(request: Request) -> Generator:
    """The generator, built once at startup from the discovered plugins."""
    generator: Generator = request.app.state.generator
    return generator


def get_catalog(request: Request) -> TechnologyCatalog:
    """The technology catalog port - the registry, seen only through the core's protocol."""
    catalog: TechnologyCatalog = request.app.state.catalog
    return catalog


def get_settings_schemas(request: Request) -> SettingsSchemaResolver:
    """The settings-schema port - the registry, seen only through the core's protocol."""
    resolver: SettingsSchemaResolver = request.app.state.settings_schemas
    return resolver


ProjectBody = Annotated[Project, Depends(project_from_body)]
ApplyBody = Annotated[ApplyCommand, Depends(apply_from_body)]
ExpectedVersion = Annotated[int | None, Depends(expected_version)]
RepositoryDep = Annotated[ProjectRepository, Depends(get_repository)]
ValidatorDep = Annotated[Validator, Depends(get_validator)]
RecommenderDep = Annotated[Recommender, Depends(get_recommender)]
GeneratorDep = Annotated[Generator, Depends(get_generator)]
CatalogDep = Annotated[TechnologyCatalog, Depends(get_catalog)]
SettingsSchemasDep = Annotated[SettingsSchemaResolver, Depends(get_settings_schemas)]
