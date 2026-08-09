"""The repository contract, run against the real SQLAlchemy repository in-process.

SQLite, not PostgreSQL - which is the point of the portable column types in ``tables``. This is
the *same* repository class that runs in production, exercising the same SQL, so the query logic
is genuinely covered on a machine with no database service. Anything that can only be true of
PostgreSQL - JSONB storage, ``SELECT ... FOR UPDATE`` under real concurrency, and that the Alembic
migration produces this schema - is asserted in ``tests/integration/test_backend_repository.py``
against a real server.

Foreign keys are switched on explicitly: SQLite ignores them unless asked, and a test dialect that
silently allows orphans would stop the delete tests from meaning anything.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from sqlalchemy import event, func, select

from dps.backend import (
    ProjectVersionRow,
    SqlAlchemyProjectRepository,
    create_engine,
    create_schema,
)
from dps.core.serialization.codec import project_to_document
from tests.contract.project_repository import ProjectRepositoryContract, a_project

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from sqlalchemy.engine.interfaces import DBAPIConnection
    from sqlalchemy.ext.asyncio import AsyncEngine
    from sqlalchemy.pool import ConnectionPoolEntry


@pytest_asyncio.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    engine = create_engine("sqlite+aiosqlite://")

    @event.listens_for(engine.sync_engine, "connect")
    def _enforce_foreign_keys(
        connection: DBAPIConnection,
        record: ConnectionPoolEntry,  # noqa: ARG001 - required by the event signature
    ) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    await create_schema(engine)
    try:
        yield engine
    finally:
        await engine.dispose()


class TestSqlAlchemyRepository(ProjectRepositoryContract):
    """The shared contract, run against the SQLAlchemy repository."""

    @pytest.fixture
    def repository(self, engine: AsyncEngine) -> SqlAlchemyProjectRepository:
        return SqlAlchemyProjectRepository(engine)


class TestStorageShape:
    @pytest.mark.asyncio
    async def test_deleting_a_project_leaves_no_orphaned_versions(
        self, engine: AsyncEngine
    ) -> None:
        """The cascade, checked by counting rows rather than by trusting the mapping."""
        repository = SqlAlchemyProjectRepository(engine)
        await repository.save(a_project())
        await repository.save(a_project())

        await repository.delete("analytics")

        async with engine.connect() as connection:
            remaining = await connection.scalar(select(func.count(ProjectVersionRow.id)))
        assert remaining == 0

    @pytest.mark.asyncio
    async def test_the_stored_document_is_the_canonical_one(self, engine: AsyncEngine) -> None:
        """Not a bespoke serialization: exactly what the codec writes to a file."""
        repository = SqlAlchemyProjectRepository(engine)
        project = a_project()
        await repository.save(project)

        async with engine.connect() as connection:
            stored = await connection.scalar(select(ProjectVersionRow.document))
        assert stored == project_to_document(project)
