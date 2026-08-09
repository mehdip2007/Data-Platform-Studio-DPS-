"""Engine and session construction, and where the database URL comes from.

Kept apart from :mod:`dps.backend.repository` so a caller can own the engine's lifetime. An engine
holds a connection pool; creating one per request is a well-known way to exhaust a database, so
the repository takes an engine rather than a URL and never disposes it.
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from dps.backend.tables import Base

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

__all__ = [
    "ASYNC_DRIVER",
    "DATABASE_URL_ENV",
    "create_engine",
    "create_schema",
    "database_url",
    "session_factory",
]

#: The one environment variable that decides where projects are stored.
DATABASE_URL_ENV = "DPS_DATABASE_URL"

#: The production target. ADR-0012 chose async from the start, and ``asyncpg`` is the async
#: PostgreSQL driver SQLAlchemy 2.0 supports.
ASYNC_DRIVER = "postgresql+asyncpg"


def database_url() -> str | None:
    """Return the configured database URL, or ``None`` if there is none.

    Returns:
        The value of ``$DPS_DATABASE_URL``, or ``None`` when it is unset or empty. ``None`` rather
        than a default: silently falling back to a local database is how a command intended for
        one store quietly writes to another. Every command that does not touch the database works
        without one configured, so its absence is not by itself an error.
    """
    return os.environ.get(DATABASE_URL_ENV) or None


def create_engine(url: str, *, echo: bool = False) -> AsyncEngine:
    """Create the async engine the repository runs on.

    Args:
        url: A SQLAlchemy connection URL naming an **async** driver -
            ``postgresql+asyncpg://...`` rather than ``postgresql://...``.
        echo: Log every statement. For debugging a query, not for production.

    Returns:
        An engine with pre-ping enabled, so a connection a database restart has already closed is
        discarded rather than handed to a caller as a confusing failure. The caller owns it and is
        responsible for disposing it.

    Raises:
        ValueError: If the URL does not name an async driver.
    """
    if "+" not in url.split("://", 1)[0]:
        raise ValueError(
            f"Database URL {url!r} names no async driver. DPS talks to the database "
            f"asynchronously (ADR-0012), so the URL must select an async driver - "
            f"{ASYNC_DRIVER}://... rather than postgresql://..., which loads the blocking "
            f"driver and fails later with an error that does not explain itself."
        )
    return create_async_engine(url, echo=echo, pool_pre_ping=True)


def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Build the session factory the repository consumes.

    ``expire_on_commit`` is off: the repository returns plain value objects built before the
    commit, and re-fetching them afterwards would be a second round trip for data it already has.
    """
    return async_sessionmaker(engine, expire_on_commit=False)


async def create_schema(engine: AsyncEngine) -> None:
    """Create every table if it does not already exist.

    For tests and for a first local run. **Alembic owns the schema in deployment** - this function
    does not stamp a revision, so a database created with it is not one Alembic can then migrate.
    """
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
