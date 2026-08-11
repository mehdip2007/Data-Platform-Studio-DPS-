"""The seam between the core and a persistence layer.

Until M6, a DPS project lived on disk as a YAML file. A server needs a database, and a database
needs an abstraction the core owns and the database implements. This is that abstraction.

The pattern is the one the four existing ports (settings, catalog, component rules, templates)
already established: the core declares *what it needs* as a ``typing.Protocol``, and the outer
layer (``dps-backend``) supplies the implementation. Dependency inversion: the abstraction lives
with the consumer, not with the provider. See ADR-0001 and ADR-0012.

Every method is ``async``. The CLI bridges to synchronous at its outermost boundary via
``asyncio.run``; the future FastAPI server is async natively. A blocking database call inside an
async endpoint is a well-known performance trap, and the persistence layer is async from the start
to avoid a rewrite when the API lands. See ADR-0012.

Two ways to address a stored project, because they answer different questions:

- ``load(name, version)`` takes the *author's* version string (``Project.version``). Nothing stops
  three saves from all carrying ``"0.1.0"``, so this resolves to the newest match.
- ``load_version(name, version_number)`` takes the *repository's* monotonic counter, which is
  unique by construction. This is the exact address, and the one rollback needs.

Until ``dps-backend`` lands in this milestone, :class:`InMemoryProjectRepository` is the default.
It is a real implementation rather than a ``None`` check scattered through callers, so call sites
can always depend on the port being present - the same reason ``PermissiveSettingsResolver``
exists.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from dps.core.errors import ProjectNotFoundError, VersionConflictError
from dps.core.serialization.codec import project_from_document, project_to_document

if TYPE_CHECKING:
    from dps.core.model import Project

__all__ = [
    "InMemoryProjectRepository",
    "ProjectInfo",
    "ProjectRepository",
    "ProjectVersionInfo",
]


@dataclass(frozen=True, slots=True)
class ProjectVersionInfo:
    """Metadata about one stored version of a project.

    Attributes:
        name: The project's slug name (``Project.name``).
        version: The author's own version string (``Project.version``, e.g. ``"0.1.0"``). Not
            unique: the repository never requires it to change between saves.
        schema_version: The document format version the document was saved under.
        version_number: The repository's monotonic per-project counter. 1-based; each save is +1.
            Unique within a project, and the only unambiguous address for a version.
        created_at: When this version was stored, in UTC.
    """

    name: str
    version: str
    schema_version: int
    version_number: int
    created_at: datetime


@dataclass(frozen=True, slots=True)
class ProjectInfo:
    """A summary of a project in the repository, for listing.

    Attributes:
        name: The project's slug name.
        latest_version: The author's version string on the most recent save.
        version_count: How many versions are stored.
        last_modified: When the most recent version was stored, in UTC.
    """

    name: str
    latest_version: str
    version_count: int
    last_modified: datetime


@runtime_checkable
class ProjectRepository(Protocol):
    """Stores and retrieves projects, with full version history.

    Every method is ``async``. The repository is append-only: :meth:`save` always creates a new
    version, never overwrites. There is no ``update``; editing a project means loading it,
    deriving a new one via ``with_*``, and saving the result. See ADR-0012.
    """

    async def save(
        self, project: Project, *, expected_version_number: int | None = None
    ) -> ProjectVersionInfo:
        """Store a project as a new version.

        Args:
            project: The project to store. If a project with the same ``name`` already exists,
                this becomes its next version; otherwise it is version 1.
            expected_version_number: The version the caller believes is newest. ``None`` - the
                default - appends unconditionally, which is what a single-user caller wants.
                An integer refuses the save unless that is genuinely the newest version, which is
                how a second author is stopped from silently reverting the first (ADR-0016).
                ``0`` means "this project must not exist yet".

        Returns:
            Metadata about the newly stored version.

        Raises:
            VersionConflictError: If ``expected_version_number`` was given and does not match the
                newest version. Never raised when it is ``None``.
        """
        ...

    async def load(self, name: str, version: str | None = None) -> Project:
        """Load a project by name, optionally at a given author version string.

        Args:
            name: The project's slug name.
            version: The author's version string (``Project.version``). ``None`` loads the newest
                version.

        Returns:
            The project. When ``version`` matches several stored versions - which it may, since
            the repository never requires the string to change between saves - the newest match
            is returned. Use :meth:`load_version` when the exact one matters.

        Raises:
            ProjectNotFoundError: If no project called ``name`` exists, or none of its versions
                carries ``version``.
        """
        ...

    async def load_version(self, name: str, version_number: int) -> Project:
        """Load one exact version of a project by the repository's counter.

        This is the unambiguous address, and what rollback is built from: reverting to version N
        is loading version N and saving it, which appends it as the newest version rather than
        destroying anything (ADR-0012).

        Args:
            name: The project's slug name.
            version_number: The 1-based monotonic counter from :attr:`ProjectVersionInfo.
                version_number`.

        Returns:
            The project at exactly that version.

        Raises:
            ProjectNotFoundError: If no project called ``name`` exists, or it has no such version
                number.
        """
        ...

    async def list_versions(self, name: str) -> tuple[ProjectVersionInfo, ...]:
        """List every version of a project, newest first.

        Args:
            name: The project's slug name.

        Returns:
            Version metadata ordered by ``version_number`` descending.

        Raises:
            ProjectNotFoundError: If no project called ``name`` exists.
        """
        ...

    async def list_projects(self) -> tuple[ProjectInfo, ...]:
        """List every project in the repository.

        Returns:
            Project summaries ordered by name.
        """
        ...

    async def delete(self, name: str) -> None:
        """Delete a project and every version of it.

        Args:
            name: The project's slug name.

        Raises:
            ProjectNotFoundError: If no project called ``name`` exists.
        """
        ...


class InMemoryProjectRepository:
    """A repository backed by an in-memory dictionary, for testing and as the default.

    Stores each version's canonical document alongside its metadata. The document is what
    :func:`~dps.core.serialization.codec.project_to_document` produces; loading goes back through
    :func:`~dps.core.serialization.codec.project_from_document`. This is deliberate: the in-memory
    repository is not a simplified model of persistence, it *is* persistence, just without a
    database behind it - so a codec bug cannot hide behind the test double.

    Not thread-safe and not shared between processes. It is a default and a test double, not a
    store anything should depend on outliving the process.
    """

    def __init__(self) -> None:
        # name -> versions, ascending by version_number, so index i holds version_number i + 1.
        self._store: dict[str, list[tuple[ProjectVersionInfo, dict[str, object]]]] = {}

    async def save(
        self, project: Project, *, expected_version_number: int | None = None
    ) -> ProjectVersionInfo:
        """Append the project as a new version and return that version's metadata."""
        versions = self._store.setdefault(project.name, [])
        if expected_version_number is not None and expected_version_number != len(versions):
            raise VersionConflictError(
                project.name, expected=expected_version_number, actual=len(versions)
            )
        info = ProjectVersionInfo(
            name=project.name,
            version=project.version,
            schema_version=project.schema_version,
            version_number=len(versions) + 1,
            created_at=datetime.now(UTC),
        )
        versions.append((info, project_to_document(project)))
        return info

    async def load(self, name: str, version: str | None = None) -> Project:
        """Load the newest version, or the newest one carrying ``version``."""
        versions = self._versions_or_raise(name, version=version)
        if version is None:
            return project_from_document(versions[-1][1])
        for info, document in reversed(versions):
            if info.version == version:
                return project_from_document(document)
        raise ProjectNotFoundError(name, version=version)

    async def load_version(self, name: str, version_number: int) -> Project:
        """Load exactly the version the repository numbered ``version_number``."""
        versions = self._versions_or_raise(name, version_number=version_number)
        if not 1 <= version_number <= len(versions):
            raise ProjectNotFoundError(name, version_number=version_number)
        return project_from_document(versions[version_number - 1][1])

    async def list_versions(self, name: str) -> tuple[ProjectVersionInfo, ...]:
        """Return every stored version of ``name``, newest first."""
        versions = self._versions_or_raise(name)
        return tuple(info for info, _ in reversed(versions))

    async def list_projects(self) -> tuple[ProjectInfo, ...]:
        """Return a summary of every stored project, ordered by name."""
        return tuple(
            sorted(
                (
                    ProjectInfo(
                        name=name,
                        latest_version=versions[-1][0].version,
                        version_count=len(versions),
                        last_modified=versions[-1][0].created_at,
                    )
                    for name, versions in self._store.items()
                ),
                key=lambda summary: summary.name,
            )
        )

    async def delete(self, name: str) -> None:
        """Remove ``name`` and every version of it."""
        self._versions_or_raise(name)
        del self._store[name]

    def _versions_or_raise(
        self,
        name: str,
        *,
        version: str | None = None,
        version_number: int | None = None,
    ) -> list[tuple[ProjectVersionInfo, dict[str, object]]]:
        """Return a project's versions, or raise naming what was actually asked for.

        The requested version is passed through so that a miss on an unknown *project* still
        reports the version the caller asked about, rather than silently widening the error to
        "no such project" and losing what they were looking for.
        """
        versions = self._store.get(name)
        if not versions:
            raise ProjectNotFoundError(name, version=version, version_number=version_number)
        return versions
