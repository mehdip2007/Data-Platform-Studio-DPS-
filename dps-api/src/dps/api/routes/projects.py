"""The project store over HTTP.

**This module must not import a ``Validator``.** Saving does not validate, and that is the same
posture the store itself takes: an architecture mid-design is exactly what someone wants to save
and come back to. Generation is gated because broken output is worse than no output; storage is
not, because refusing to save work in progress is worse than storing it. See ADR-0013.

These handlers are ``async def``: the repository is async all the way down (ADR-0012), so there is
no bridge and no thread pool on this path.

Nothing here catches ``ProjectNotFoundError``. It propagates to the handler in
:mod:`dps.api.errors`, which renders it as a 404 carrying the message the core already wrote.
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from dps.api.dependencies import ExpectedVersion, ProjectBody, RepositoryDep
from dps.api.schemas import (
    ProjectDocument,
    ProjectsResponse,
    SavedVersion,
    VersionsResponse,
)
from dps.core.errors import ProjectNotFoundError
from dps.core.ports import ProjectRepository, ProjectVersionInfo
from dps.core.serialization import project_to_document

__all__ = ["router"]


async def _target_version(
    repository: ProjectRepository, name: str, version: str | None
) -> ProjectVersionInfo:
    """Resolve a name and an optional author version string to one exact stored version.

    One helper rather than a ``try`` in the route, so route handlers still catch nothing. It owns
    the whole lookup, including the one wrinkle: ``list_versions`` knows nothing about the version
    string, so its "no such project" has to be re-raised carrying the version the caller actually
    asked for. Widening the miss to "no such project" would lose what they were looking for -
    which the error type is built to preserve, and which a test pins.

    Raises:
        ProjectNotFoundError: If the project does not exist, or no stored version carries
            ``version``.
    """
    try:
        versions = await repository.list_versions(name)
    except ProjectNotFoundError:
        if version is None:
            raise
        raise ProjectNotFoundError(name, version=version) from None

    if version is None:
        return versions[0]
    for candidate in versions:
        if candidate.version == version:
            return candidate
    raise ProjectNotFoundError(name, version=version)


router = APIRouter(prefix="/projects", tags=["projects"])


@router.post(
    "",
    response_model=SavedVersion,
    status_code=status.HTTP_201_CREATED,
    summary="Save a project as a new version",
)
async def save(
    project: ProjectBody,
    repository: RepositoryDep,
    response: Response,
    expected: ExpectedVersion = None,
) -> SavedVersion:
    """Store a project. Always appends; there is no update.

    Send ``If-Match: "<version_number>"`` - the ETag from the load - to refuse the save if someone
    else stored a version in the meantime. Without it the save appends unconditionally, which is
    what a single-user caller wants and what every pre-ADR-0016 client does.

    The response carries an ``ETag`` for the version just written, so a client can save repeatedly
    without re-reading.

    Raises:
        VersionConflictError: 409, when ``If-Match`` names a version that is no longer newest.
            ``detail.actual`` names the version to load. Not raised without the header.
    """
    info = await repository.save(project, expected_version_number=expected)
    response.headers["ETag"] = f'"{info.version_number}"'
    return SavedVersion.of(info)


@router.get(
    "",
    response_model=ProjectsResponse,
    summary="List every stored project",
)
async def list_projects(repository: RepositoryDep) -> ProjectsResponse:
    """Every project, ordered by name.

    An empty store is a 200 with an empty list, not a 404: "nothing stored yet" is an answer, and
    the caller named nothing that was expected to exist.
    """
    return ProjectsResponse.of(await repository.list_projects())


@router.get(
    "/{name}",
    response_model=ProjectDocument,
    summary="Load a project",
)
async def load(
    name: str,
    repository: RepositoryDep,
    response: Response,
    version: str | None = Query(
        default=None,
        description=(
            "The author's own version string. NOT an exact address - it is not unique, so this "
            "returns the newest version carrying it. Use /versions/{version_number} to name one "
            "version exactly."
        ),
    ),
) -> ProjectDocument:
    """The newest version, or the newest one carrying ``version``.

    The returned document can be posted straight back to this endpoint or to any operation with no
    translation, because it is the same canonical document throughout.
    """
    # Resolved to an exact version_number first, then loaded by it - rather than calling
    # repository.load() and asking for the newest number separately. Two queries either way, but
    # this way the document and the ETag are guaranteed to be the same version. The other order
    # has a window: a concurrent save between the two calls would return an ETag newer than the
    # document, and the client would then save against a version it never saw (ADR-0016).
    target = await _target_version(repository, name, version)
    response.headers["ETag"] = f'"{target.version_number}"'
    document = project_to_document(await repository.load_version(name, target.version_number))
    return ProjectDocument(project=document)


@router.get(
    "/{name}/versions",
    response_model=VersionsResponse,
    summary="List a project's versions",
)
async def list_versions(name: str, repository: RepositoryDep) -> VersionsResponse:
    """Every stored version, newest first.

    Both numbers are reported side by side because one of them is ambiguous and the other is not.
    """
    return VersionsResponse.of(name, await repository.list_versions(name))


@router.get(
    "/{name}/versions/{version_number}",
    response_model=ProjectDocument,
    summary="Load one exact version",
)
async def load_version(
    name: str,
    version_number: int,
    repository: RepositoryDep,
    response: Response,
) -> ProjectDocument:
    """Exactly that version - the address to use for anything reproducible.

    Rollback is this call followed by a save, which appends rather than destroys.
    """
    document = project_to_document(await repository.load_version(name, version_number))
    # The address IS the entity tag here, so no second query is needed.
    response.headers["ETag"] = f'"{version_number}"'
    return ProjectDocument(project=document)


@router.delete(
    "/{name}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a project and its entire history",
)
async def delete(name: str, repository: RepositoryDep) -> Response:
    """Remove the project and every version of it.

    There is no soft delete and no undo, and - until authentication exists - nothing at all stands
    between this endpoint and anyone who can reach the port. See docs/api/limitations.md.
    """
    await repository.delete(name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
