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

from dps.api.dependencies import ProjectBody, RepositoryDep
from dps.api.schemas import (
    ProjectDocument,
    ProjectsResponse,
    SavedVersion,
    VersionsResponse,
)
from dps.core.serialization import project_to_document

__all__ = ["router"]

router = APIRouter(prefix="/projects", tags=["projects"])


@router.post(
    "",
    response_model=SavedVersion,
    status_code=status.HTTP_201_CREATED,
    summary="Save a project as a new version",
)
async def save(project: ProjectBody, repository: RepositoryDep) -> SavedVersion:
    """Store a project. Always appends; there is no update.

    Concurrent saves both succeed and both get a version - the store serialises the numbering so
    neither is lost. Neither client is told the other happened, which is the gap optimistic
    concurrency will close.
    """
    return SavedVersion.of(await repository.save(project))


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
    return ProjectDocument(project=project_to_document(await repository.load(name, version)))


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
) -> ProjectDocument:
    """Exactly that version - the address to use for anything reproducible.

    Rollback is this call followed by a save, which appends rather than destroys.
    """
    document = project_to_document(await repository.load_version(name, version_number))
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
