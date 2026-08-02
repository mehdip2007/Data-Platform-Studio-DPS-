"""Forward migration of project documents between schema versions.

Project files are committed to Git and outlive the DPS build that wrote them, so the format needs
an upgrade path from the first release rather than from the first time it hurts. Retrofitting
versioning after users have files is the expensive version of this problem; a version field and
an empty migration table is the cheap one. See ADR-0004.

Migrations operate on plain documents, never on :class:`~dps.core.model.project.Project`
instances. A model can only represent the *current* schema, so by the time a document has been
parsed into one it is already too late to migrate it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Any

from dps.core.errors import ProjectDecodeError, UnsupportedSchemaVersionError
from dps.core.model.project import SCHEMA_VERSION

__all__ = [
    "EARLIEST_SUPPORTED_VERSION",
    "Migration",
    "migrate",
    "register_migration",
    "registered_migrations",
]

#: The oldest document version this build can read and upgrade.
EARLIEST_SUPPORTED_VERSION = 1

Migration = Callable[[dict[str, Any]], dict[str, Any]]
"""Upgrades a document by exactly one version. Must not mutate its argument."""

_MIGRATIONS: dict[int, Migration] = {}


def register_migration(from_version: int) -> Callable[[Migration], Migration]:
    """Register a migration that upgrades a document from ``from_version`` to the next version.

    Args:
        from_version: The version the migration reads.

    Returns:
        A decorator that registers the function and returns it unchanged.

    Raises:
        ValueError: If a migration is already registered for that version. Two migrations for one
            version would make the upgrade path depend on import order.
    """

    def decorator(migration: Migration) -> Migration:
        if from_version in _MIGRATIONS:
            raise ValueError(
                f"A migration from schema version {from_version} is already registered. The "
                f"upgrade path must be a single chain, otherwise which migration runs would "
                f"depend on import order."
            )
        _MIGRATIONS[from_version] = migration
        return migration

    return decorator


def registered_migrations() -> Mapping[int, Migration]:
    """Return the migration table, keyed by the version each migration reads.

    Returns:
        A read-only snapshot of the registry.
    """
    return dict(_MIGRATIONS)


def migrate(document: Mapping[str, Any]) -> dict[str, Any]:
    """Upgrade a project document to the current schema version.

    Args:
        document: A decoded project document.

    Returns:
        A new document at :data:`~dps.core.model.project.SCHEMA_VERSION`. If the document is
        already current, an equal copy is returned.

    Raises:
        ProjectDecodeError: If ``schema_version`` is present but is not an integer.
        UnsupportedSchemaVersionError: If the document is newer than this build, or older with no
            registered migration path to the present.
    """
    working = dict(document)
    version = _read_version(working)

    if version > SCHEMA_VERSION or version < EARLIEST_SUPPORTED_VERSION:
        raise UnsupportedSchemaVersionError(version, SCHEMA_VERSION)

    while version < SCHEMA_VERSION:
        migration = _MIGRATIONS.get(version)
        if migration is None:
            raise UnsupportedSchemaVersionError(version, SCHEMA_VERSION)
        working = migration(working)
        version += 1
        working["schema_version"] = version

    working["schema_version"] = SCHEMA_VERSION
    return working


def _read_version(document: Mapping[str, Any]) -> int:
    raw = document.get("schema_version")
    if raw is None:
        # Written before the field existed; treat it as the oldest format we know.
        return EARLIEST_SUPPORTED_VERSION
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ProjectDecodeError(
            f"schema_version must be an integer, got {raw!r}. The version selects which "
            f"migrations to run, so it cannot be inferred from a non-numeric value."
        )
    return raw
