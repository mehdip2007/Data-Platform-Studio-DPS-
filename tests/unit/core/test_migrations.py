"""Tests for schema versioning and the migration chain."""

from __future__ import annotations

from typing import Any

import pytest

from dps.core.errors import ProjectDecodeError, UnsupportedSchemaVersionError
from dps.core.model import SCHEMA_VERSION
from dps.core.serialization import migrations
from dps.core.serialization.migrations import (
    EARLIEST_SUPPORTED_VERSION,
    migrate,
    register_migration,
    registered_migrations,
)


@pytest.fixture
def isolated_registry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run a test against an empty migration registry, leaving the real one untouched."""
    monkeypatch.setattr(migrations, "_MIGRATIONS", {})


class TestCurrentVersion:
    def test_current_document_passes_through(self) -> None:
        document = {"schema_version": SCHEMA_VERSION, "name": "demo"}
        assert migrate(document) == document

    def test_missing_version_is_treated_as_the_earliest(self) -> None:
        assert migrate({"name": "demo"})["schema_version"] == SCHEMA_VERSION

    def test_input_is_not_mutated(self) -> None:
        document: dict[str, Any] = {"name": "demo"}
        migrate(document)
        assert document == {"name": "demo"}

    def test_no_migrations_are_needed_yet(self) -> None:
        assert registered_migrations() == {}

    def test_earliest_supported_is_the_first_release(self) -> None:
        assert EARLIEST_SUPPORTED_VERSION == 1


class TestUnsupportedVersions:
    def test_newer_document_explains_that_dps_must_be_upgraded(self) -> None:
        with pytest.raises(UnsupportedSchemaVersionError) as caught:
            migrate({"schema_version": SCHEMA_VERSION + 1, "name": "demo"})
        assert "newer version of DPS" in str(caught.value)
        assert caught.value.found == SCHEMA_VERSION + 1
        assert caught.value.supported == SCHEMA_VERSION

    def test_version_below_the_earliest_supported(self) -> None:
        with pytest.raises(UnsupportedSchemaVersionError):
            migrate({"schema_version": 0, "name": "demo"})

    @pytest.mark.parametrize("raw", ["1", 1.0, "one", [1]])
    def test_non_integer_version_is_a_decode_error(self, raw: Any) -> None:
        with pytest.raises(ProjectDecodeError, match="must be an integer"):
            migrate({"schema_version": raw, "name": "demo"})

    def test_booleans_are_not_accepted_as_integers(self) -> None:
        # bool is a subclass of int; `schema_version: true` is a typo, not version 1.
        with pytest.raises(ProjectDecodeError, match="must be an integer"):
            migrate({"schema_version": True, "name": "demo"})


@pytest.mark.usefixtures("isolated_registry")
class TestRegistry:
    def test_registration_returns_the_function_unchanged(self) -> None:
        def upgrade(document: dict[str, Any]) -> dict[str, Any]:
            return document

        assert register_migration(1)(upgrade) is upgrade
        assert registered_migrations() == {1: upgrade}

    def test_registry_snapshot_is_a_copy(self) -> None:
        def upgrade(document: dict[str, Any]) -> dict[str, Any]:
            return document

        register_migration(1)(upgrade)
        snapshot = dict(registered_migrations())
        snapshot.clear()
        assert registered_migrations() != {}

    def test_two_migrations_for_one_version_are_rejected(self) -> None:
        def first(document: dict[str, Any]) -> dict[str, Any]:
            return document

        def second(document: dict[str, Any]) -> dict[str, Any]:
            return document

        register_migration(1)(first)
        with pytest.raises(ValueError, match="already registered"):
            register_migration(1)(second)


class TestMigrationChain:
    def test_a_chain_runs_in_order(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Simulate a future schema version 3 and check both hops run, in sequence."""
        applied: list[int] = []

        def to_v2(document: dict[str, Any]) -> dict[str, Any]:
            applied.append(2)
            return {**document, "added_in_v2": True}

        def to_v3(document: dict[str, Any]) -> dict[str, Any]:
            applied.append(3)
            return {**document, "added_in_v3": True}

        monkeypatch.setattr(migrations, "SCHEMA_VERSION", 3)
        monkeypatch.setattr(migrations, "_MIGRATIONS", {1: to_v2, 2: to_v3})

        result = migrate({"schema_version": 1, "name": "demo"})

        assert applied == [2, 3]
        assert result["schema_version"] == 3
        assert result["added_in_v2"] is True
        assert result["added_in_v3"] is True

    def test_a_gap_in_the_chain_is_reported(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(migrations, "SCHEMA_VERSION", 3)
        monkeypatch.setattr(migrations, "_MIGRATIONS", {})

        with pytest.raises(UnsupportedSchemaVersionError, match="No migration is registered"):
            migrate({"schema_version": 1, "name": "demo"})
