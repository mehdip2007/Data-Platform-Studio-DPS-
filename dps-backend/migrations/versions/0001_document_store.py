"""The document store: projects and their append-only versions.

The initial schema from ADR-0012. Two tables, no relational decomposition of the model: each
version holds the canonical JSON document the codec produces, in a JSONB column.

``gen_random_uuid()`` is built into PostgreSQL 13 and later. On an older server this migration
fails at the default rather than silently producing null ids, which is the right way round.

Revision ID: 0001_document_store
Revises:
Created: 2026-08-08
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_document_store"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the two tables the document store is built from."""
    op.create_table(
        "projects",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=63), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_projects"),
    )
    # A unique *index*, not a unique constraint. The two are near-interchangeable in PostgreSQL,
    # but `unique=True, index=True` on the mapped column renders an index - and the integration
    # suite compares this migration against the ORM's metadata, so "near-interchangeable" is not
    # good enough. It is the name a project is looked up by on every read, so it wants the index
    # either way.
    op.create_index("ix_projects_name", "projects", ["name"], unique=True)
    op.create_table(
        "project_versions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("project_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("user_version", sa.String(length=63), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_project_versions"),
        # Deleting a project deletes its history. ADR-0012 has no soft delete in M6.
        sa.ForeignKeyConstraint(
            ["project_id"],
            ["projects.id"],
            name="fk_project_versions_project_id",
            ondelete="CASCADE",
        ),
        # The monotonic counter is unique per project, which is what makes it a usable address
        # for one version and what stops two concurrent saves claiming the same number.
        sa.UniqueConstraint("project_id", "version_number", name="uq_project_version_number"),
    )
    op.create_index(
        "ix_project_versions_project_id",
        "project_versions",
        ["project_id"],
    )


def downgrade() -> None:
    """Drop both tables. project_versions first: it holds the foreign key."""
    op.drop_index("ix_project_versions_project_id", table_name="project_versions")
    op.drop_table("project_versions")
    op.drop_index("ix_projects_name", table_name="projects")
    op.drop_table("projects")
