"""``ProjectRepository`` over PostgreSQL.

The behavioural contract is the one ``InMemoryProjectRepository`` in the core already defines, and
the integration suite runs the same expectations against both. That is the point of the port: the
database is an implementation detail of persistence, not a different kind of persistence.

Everything here is append-only. There is no UPDATE of a stored version anywhere in this module,
and the only DELETE removes a whole project (ADR-0012).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import func, select

from dps.backend.database import session_factory
from dps.backend.tables import ProjectRow, ProjectVersionRow
from dps.core.errors import ProjectNotFoundError, VersionConflictError
from dps.core.ports.projects import ProjectInfo, ProjectVersionInfo
from dps.core.serialization.codec import project_from_document, project_to_document

if TYPE_CHECKING:
    from uuid import UUID

    from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

    from dps.core.model import Project

__all__ = ["SqlAlchemyProjectRepository"]


class SqlAlchemyProjectRepository:
    """Stores projects as canonical documents in PostgreSQL, one row per version.

    Args:
        engine: The async engine to run on. The repository does not own it and never disposes it -
            the caller decides its lifetime, because an engine holds a connection pool that should
            outlive any one operation.
    """

    def __init__(self, engine: AsyncEngine) -> None:
        self._sessions = session_factory(engine)

    async def save(
        self, project: Project, *, expected_version_number: int | None = None
    ) -> ProjectVersionInfo:
        """Append the project as a new version, creating the project row on first save.

        Concurrent saves of the same project are serialised by locking the project row for the
        duration of the transaction. Without it, two callers could read the same maximum version
        number and race; the unique constraint would catch that, but as an integrity error rather
        than as the next version, which is not what either caller asked for.

        When ``expected_version_number`` is given, the comparison happens **inside that same
        lock**, between reading the maximum and inserting. That placement is the whole guarantee:
        anywhere else and the check could pass and then stop being true before the insert
        (ADR-0016).
        """
        async with self._sessions.begin() as session:
            row = await self._locked_project(session, project.name)
            if row is None:
                if expected_version_number:
                    # Nothing to lock and nothing to append to. Reported as a conflict against
                    # version 0 rather than "not found": the caller's expectation is what failed.
                    raise VersionConflictError(
                        project.name, expected=expected_version_number, actual=0
                    )
                row = ProjectRow(name=project.name)
                session.add(row)
                await session.flush()

            highest = await session.scalar(
                select(func.max(ProjectVersionRow.version_number)).where(
                    ProjectVersionRow.project_id == row.id
                )
            )
            if expected_version_number is not None and expected_version_number != (highest or 0):
                raise VersionConflictError(
                    project.name, expected=expected_version_number, actual=highest or 0
                )

            version = ProjectVersionRow(
                project_id=row.id,
                version_number=(highest or 0) + 1,
                user_version=project.version,
                schema_version=project.schema_version,
                document=project_to_document(project),
            )
            session.add(version)
            await session.flush()
            # No refresh: created_at is generated client-side (see tables._now), so every field
            # the caller gets back is already known without a second round trip.
            return _version_info(project.name, version)

    async def load(self, name: str, version: str | None = None) -> Project:
        """Load the newest version, or the newest one carrying the author's ``version`` string."""
        async with self._sessions() as session:
            project_id = await self._project_id(session, name, version=version)
            query = (
                select(ProjectVersionRow)
                .where(ProjectVersionRow.project_id == project_id)
                .order_by(ProjectVersionRow.version_number.desc())
                .limit(1)
            )
            if version is not None:
                query = query.where(ProjectVersionRow.user_version == version)

            row = await session.scalar(query)
            if row is None:
                raise ProjectNotFoundError(name, version=version)
            return _project(row)

    async def load_version(self, name: str, version_number: int) -> Project:
        """Load exactly the version the repository numbered ``version_number``."""
        async with self._sessions() as session:
            project_id = await self._project_id(session, name, version_number=version_number)
            row = await session.scalar(
                select(ProjectVersionRow).where(
                    ProjectVersionRow.project_id == project_id,
                    ProjectVersionRow.version_number == version_number,
                )
            )
            if row is None:
                raise ProjectNotFoundError(name, version_number=version_number)
            return _project(row)

    async def list_versions(self, name: str) -> tuple[ProjectVersionInfo, ...]:
        """Return every stored version of ``name``, newest first."""
        async with self._sessions() as session:
            project_id = await self._project_id(session, name)
            rows = await session.scalars(
                select(ProjectVersionRow)
                .where(ProjectVersionRow.project_id == project_id)
                .order_by(ProjectVersionRow.version_number.desc())
            )
            return tuple(_version_info(name, row) for row in rows)

    async def list_projects(self) -> tuple[ProjectInfo, ...]:
        """Return a summary of every stored project, ordered by name.

        One grouped query rather than a query per project: a listing that issues N+1 round trips
        is the standard way this endpoint becomes the slow one.
        """
        newest = (
            select(
                ProjectVersionRow.project_id,
                func.max(ProjectVersionRow.version_number).label("highest"),
                func.count(ProjectVersionRow.id).label("total"),
            )
            .group_by(ProjectVersionRow.project_id)
            .subquery()
        )
        async with self._sessions() as session:
            rows = await session.execute(
                select(
                    ProjectRow.name,
                    ProjectVersionRow.user_version,
                    newest.c.total,
                    ProjectVersionRow.created_at,
                )
                .join(newest, newest.c.project_id == ProjectRow.id)
                .join(
                    ProjectVersionRow,
                    (ProjectVersionRow.project_id == ProjectRow.id)
                    & (ProjectVersionRow.version_number == newest.c.highest),
                )
                .order_by(ProjectRow.name)
            )
            return tuple(
                ProjectInfo(
                    name=name,
                    latest_version=user_version,
                    version_count=total,
                    last_modified=created_at,
                )
                for name, user_version, total, created_at in rows
            )

    async def delete(self, name: str) -> None:
        """Remove ``name`` and, by cascade, every version of it.

        Deleted through the ORM rather than with a bulk ``DELETE`` statement. The foreign key
        declares ``ON DELETE CASCADE``, but SQLite does not enforce foreign keys unless asked to,
        so a bulk delete would leave orphaned versions there and none on PostgreSQL - a difference
        between the test dialect and the production one, which is the kind of difference that
        makes a test suite stop meaning anything.
        """
        async with self._sessions.begin() as session:
            row = await session.scalar(select(ProjectRow).where(ProjectRow.name == name))
            if row is None:
                raise ProjectNotFoundError(name)
            await session.delete(row)

    async def _locked_project(self, session: AsyncSession, name: str) -> ProjectRow | None:
        row: ProjectRow | None = await session.scalar(
            select(ProjectRow).where(ProjectRow.name == name).with_for_update()
        )
        return row

    async def _project_id(
        self,
        session: AsyncSession,
        name: str,
        *,
        version: str | None = None,
        version_number: int | None = None,
    ) -> UUID:
        """Resolve a project name to its id, or raise naming what the caller actually asked for.

        The requested version is carried into the error so that a miss on an unknown *project*
        still reports the version the caller wanted, rather than widening to "no such project" and
        losing it.
        """
        project_id = await session.scalar(select(ProjectRow.id).where(ProjectRow.name == name))
        if project_id is None:
            raise ProjectNotFoundError(name, version=version, version_number=version_number)
        return project_id


def _project(row: ProjectVersionRow) -> Project:
    """Rebuild a project from a stored document.

    Goes through the same codec as loading from a YAML file, so a document written under an older
    schema version is migrated on load exactly as a file would be (ADR-0004).
    """
    return project_from_document(row.document)


def _version_info(name: str, row: ProjectVersionRow) -> ProjectVersionInfo:
    return ProjectVersionInfo(
        name=name,
        version=row.user_version,
        schema_version=row.schema_version,
        version_number=row.version_number,
        created_at=row.created_at,
    )
