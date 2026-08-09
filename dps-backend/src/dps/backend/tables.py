"""The two tables the document store is built from.

Named ``tables`` rather than ``models`` on purpose: in DPS, "the model" is the Canonical Project
Model, and these are not it. They are the storage of one, and conflating the two names is the first
step toward conflating the two concepts (ADR-0012 rejects exactly that conflation when it rejects
SQLModel).

There is no components table and no connections table. Each version holds the canonical JSON
document the codec already produces. The codec's round-trip property test is the guarantee that
nothing is lost, which is why a second mapping between the model and a relational schema is not
needed - and not wanted, since two representations of one fact is how they diverge (ADR-0003).

**Every column type here is dialect-portable**, and that is a testing decision rather than a
promise of multi-database support. PostgreSQL is the production target; SQLite is what lets the
behavioural contract run in-process, so the repository is covered on a machine with no database
service. ``JSONB`` and ``UUID`` still appear on PostgreSQL - see ``DOCUMENT`` below.
"""

# Every name used inside a ``Mapped[...]`` annotation must be importable at *runtime*: SQLAlchemy
# resolves those annotations when the class is declared, not when a type checker reads them. Moving
# ``datetime`` under ``TYPE_CHECKING`` type-checks cleanly and then fails at import with
# "Could not resolve all types within mapped annotation".
from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

__all__ = ["DOCUMENT", "Base", "ProjectRow", "ProjectVersionRow"]

#: The longest a project name can be, from ``dps.core.model.primitives.SLUG_PATTERN``. Mirrored
#: rather than imported so a model change that widens the slug fails the migration review here
#: instead of silently truncating in the database.
NAME_LENGTH = 63

#: ``JSONB`` on PostgreSQL - which is what keeps a future cross-project query possible without
#: decomposing the document - and plain ``JSON`` on any other dialect. Same Python type either way.
DOCUMENT = JSON().with_variant(JSONB(), "postgresql")


def _now() -> datetime:
    """An aware UTC timestamp.

    Client-side rather than ``server_default=now()``. Two reasons, and they agree: SQLite hands
    back naive datetimes, so a ``created_at`` whose tz-awareness depends on the dialect is a trap
    for every caller that compares two of them; and a server default is only readable after a
    round trip back to the database for a value the application could have produced itself.
    """
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """The declarative base for every DPS table."""


class ProjectRow(Base):
    """One project, identified by the slug name its versions share."""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(NAME_LENGTH), unique=True, nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    versions: Mapped[list[ProjectVersionRow]] = relationship(
        back_populates="project",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ProjectVersionRow(Base):
    """One stored version of a project. Append-only: rows are never updated (ADR-0012).

    Two version numbers live here and they are not the same thing. ``user_version`` is the
    author's string, which they need never change; ``version_number`` is this table's monotonic
    per-project counter, unique by constraint, and the only unambiguous address for a version.
    """

    __tablename__ = "project_versions"
    __table_args__ = (
        UniqueConstraint("project_id", "version_number", name="uq_project_version_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    user_version: Mapped[str] = mapped_column(String(NAME_LENGTH), nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    document: Mapped[dict[str, Any]] = mapped_column(DOCUMENT, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_now
    )

    project: Mapped[ProjectRow] = relationship(back_populates="versions")
