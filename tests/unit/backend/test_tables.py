"""Tests for the storage schema itself.

Pure metadata inspection - no database. These pin the decisions ADR-0012 made about *shape*: two
tables, a JSONB document rather than a decomposition, a cascade, and a per-project unique counter.
A change to any of them should have to be argued for, not arrive as a diff nobody noticed.
"""

from __future__ import annotations

from sqlalchemy import DateTime, UniqueConstraint

from dps.backend import Base, ProjectRow, ProjectVersionRow, create_engine


class TestSchemaShape:
    def test_the_store_is_two_tables(self) -> None:
        """No components table, no connections table: the document is the decomposition."""
        assert set(Base.metadata.tables) == {"projects", "project_versions"}

    def test_the_document_is_one_column_and_jsonb_on_postgres(self) -> None:
        """The variant, checked as the DDL PostgreSQL actually gets.

        That the non-PostgreSQL side works is proven better elsewhere: the whole repository
        contract runs on SQLite in ``test_repository.py``, which is stronger evidence than a
        rendered type name.
        """
        column = Base.metadata.tables["project_versions"].columns["document"]
        postgres = create_engine("postgresql+asyncpg://localhost/dps").dialect
        assert not column.nullable
        assert column.type.compile(postgres) == "JSONB"

    def test_a_project_name_is_unique(self) -> None:
        """Versions are addressed under one name, so the name is the project's identity."""
        assert Base.metadata.tables["projects"].columns["name"].unique

    def test_the_version_counter_is_unique_per_project(self) -> None:
        """What makes version_number a usable address, and what serialises concurrent saves."""
        constraints = {
            tuple(sorted(column.name for column in constraint.columns))
            for constraint in Base.metadata.tables["project_versions"].constraints
            if isinstance(constraint, UniqueConstraint)
        }
        assert ("project_id", "version_number") in constraints

    def test_deleting_a_project_cascades_to_its_versions(self) -> None:
        """ADR-0012 has no soft delete in M6: delete removes the history with the project."""
        foreign_keys = list(Base.metadata.tables["project_versions"].foreign_keys)
        assert len(foreign_keys) == 1
        assert foreign_keys[0].ondelete == "CASCADE"

    def test_timestamps_are_timezone_aware(self) -> None:
        """A naive timestamp column is how a UTC guarantee quietly stops being one."""
        for table in ("projects", "project_versions"):
            column_type = Base.metadata.tables[table].columns["created_at"].type
            assert isinstance(column_type, DateTime)
            assert column_type.timezone

    def test_both_version_columns_exist_and_are_distinct(self) -> None:
        """The author's string and the repository's counter are different facts."""
        columns = Base.metadata.tables["project_versions"].columns
        assert columns["user_version"].type.python_type is str
        assert columns["version_number"].type.python_type is int


class TestMappings:
    def test_rows_are_mapped_to_their_tables(self) -> None:
        assert ProjectRow.__tablename__ in Base.metadata.tables
        assert ProjectVersionRow.__tablename__ in Base.metadata.tables

    def test_a_version_row_can_be_built_in_memory(self) -> None:
        """Mapped annotations resolve at class-declaration time, so this is a real check."""
        row = ProjectVersionRow(
            version_number=1,
            user_version="0.1.0",
            schema_version=1,
            document={"schema_version": 1, "name": "analytics"},
        )
        assert row.document["name"] == "analytics"
