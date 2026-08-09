"""Persistence for Data Platform Studio.

Implements ``dps.core.ports.projects.ProjectRepository`` over PostgreSQL, as a versioned document
store rather than a relational decomposition of the model. Import from here; the module split
keeps files reviewable, but this package is the API. See ADR-0012.
"""

from dps.backend.database import (
    ASYNC_DRIVER,
    DATABASE_URL_ENV,
    create_engine,
    create_schema,
    database_url,
    session_factory,
)
from dps.backend.repository import SqlAlchemyProjectRepository
from dps.backend.tables import DOCUMENT, Base, ProjectRow, ProjectVersionRow

__all__ = [
    "ASYNC_DRIVER",
    "DATABASE_URL_ENV",
    "DOCUMENT",
    "Base",
    "ProjectRow",
    "ProjectVersionRow",
    "SqlAlchemyProjectRepository",
    "create_engine",
    "create_schema",
    "database_url",
    "session_factory",
]
