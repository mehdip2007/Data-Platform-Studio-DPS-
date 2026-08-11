"""The repository contract, run against a real PostgreSQL.

Skipped unless ``$DPS_DATABASE_URL`` names a database to run against, so ``make check`` on a
machine with no PostgreSQL still passes (ADR-0012). CI configures one, which is where these
actually run.

The schema is built by running the Alembic migration rather than by ``create_all``, so the
migration is exercised by every test here instead of being a file nobody executes until
production.

    export DPS_DATABASE_URL=postgresql+asyncpg://localhost/dps_test
    uv run pytest tests/integration -m integration
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import text

from dps.backend import Base, SqlAlchemyProjectRepository, create_engine, database_url
from dps.core.errors import VersionConflictError
from dps.core.ports import ProjectVersionInfo
from tests.contract.project_repository import ProjectRepositoryContract, a_project

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator

    from sqlalchemy.ext.asyncio import AsyncEngine

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        database_url() is None,
        reason="no $DPS_DATABASE_URL configured; these need a real PostgreSQL",
    ),
]

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "dps-backend" / "alembic.ini"


def _alembic_config(url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture(scope="session")
def _database_url() -> str:
    url = database_url()
    assert url is not None  # guarded by the skipif above
    return url


@pytest.fixture(scope="session")
def _migrated(_database_url: str) -> Iterator[str]:
    """Bring the database to head, and put it back to empty afterwards.

    A synchronous fixture on purpose. Alembic's ``env.py`` calls ``asyncio.run``, which raises if
    a loop is already running, so the migration has to happen outside any async test's loop.
    """
    config = _alembic_config(_database_url)
    command.upgrade(config, "head")
    yield _database_url
    command.downgrade(config, "base")


@pytest_asyncio.fixture
async def engine(_migrated: str) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(_migrated)
    async with engine.begin() as connection:
        # Every test starts from empty. TRUNCATE rather than a per-test schema: it is one
        # statement, and the cascade keeps the two tables consistent.
        await connection.execute(text("TRUNCATE projects, project_versions CASCADE"))
    try:
        yield engine
    finally:
        await engine.dispose()


class TestPostgresRepository(ProjectRepositoryContract):
    """The shared contract, run against PostgreSQL."""

    @pytest.fixture
    def repository(self, engine: AsyncEngine) -> SqlAlchemyProjectRepository:
        return SqlAlchemyProjectRepository(engine)


class TestSchema:
    @pytest.mark.asyncio
    async def test_the_migration_matches_the_orm_metadata(self, engine: AsyncEngine) -> None:
        """The drift guard: a table changed in code but not in a migration fails here.

        The same discipline as the committed JSON Schema - generated and checked, so the two
        cannot quietly disagree.
        """

        def _diff(connection: object) -> list[object]:
            context = MigrationContext.configure(connection)  # type: ignore[arg-type]
            return list(compare_metadata(context, Base.metadata))

        async with engine.connect() as connection:
            differences = await connection.run_sync(_diff)

        assert differences == [], f"schema drift between the ORM and the migration: {differences}"

    @pytest.mark.asyncio
    async def test_the_document_is_stored_as_jsonb_not_text(self, engine: AsyncEngine) -> None:
        """JSONB is what keeps a future cross-project query possible without decomposing."""
        async with engine.connect() as connection:
            data_type = await connection.scalar(
                text(
                    "SELECT data_type FROM information_schema.columns "
                    "WHERE table_name = 'project_versions' AND column_name = 'document'"
                )
            )
        assert data_type == "jsonb"


class TestConcurrency:
    @pytest.mark.asyncio
    async def test_concurrent_saves_get_distinct_version_numbers(self, engine: AsyncEngine) -> None:
        """The row lock in save() is what stops two callers claiming the same number.

        Without it both transactions read the same MAX and one dies on the unique constraint,
        which is a failure rather than the next version either caller asked for.
        """
        repository = SqlAlchemyProjectRepository(engine)
        await repository.save(a_project())

        results = await asyncio.gather(
            repository.save(a_project()),
            repository.save(a_project()),
            repository.save(a_project()),
        )

        assert sorted(info.version_number for info in results) == [2, 3, 4]

    @pytest.mark.asyncio
    async def test_only_one_of_two_racing_compare_and_swaps_wins(self, engine: AsyncEngine) -> None:
        """The exact scenario ADR-0016 exists for, against a real server.

        Two authors both loaded version 1 and both save expecting it. Serialising the *numbering*
        is not enough - that is what M6 already did, and it let both through as versions 2 and 3.
        The compare happens inside the same row lock, so the second transaction reads the maximum
        only after the first has committed, sees 2 rather than 1, and is refused.

        In-process against SQLite this passes trivially because the two coroutines interleave
        predictably. Here the transactions are genuinely concurrent, which is the only place the
        placement of the check inside the lock is actually under test.
        """
        repository = SqlAlchemyProjectRepository(engine)
        await repository.save(a_project())

        results = await asyncio.gather(
            repository.save(a_project(), expected_version_number=1),
            repository.save(a_project(), expected_version_number=1),
            return_exceptions=True,
        )

        winners = [r for r in results if isinstance(r, ProjectVersionInfo)]
        losers = [r for r in results if isinstance(r, VersionConflictError)]
        assert len(winners) == 1, f"expected exactly one save to win, got {results}"
        assert len(losers) == 1, f"expected exactly one conflict, got {results}"
        assert winners[0].version_number == 2
        assert losers[0].expected == 1
        assert losers[0].actual == 2

        # And the loser really wrote nothing: two versions exist, not three.
        assert len(await repository.list_versions("analytics")) == 2
