"""Tests for the persistence port and the in-memory repository that ships with it.

The behavioural expectations live in ``tests/contract/project_repository.py`` and run against
every implementation. What is here is what is specific to *this* one, plus the port's value types
and its error.

The in-memory repository is not a simplified stand-in for a database: it stores canonical
documents and reloads them through the codec, exactly as the SQLAlchemy implementation does, so a
codec bug cannot pass here and fail in production.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from dps.core.errors import DpsError, ProjectNotFoundError
from dps.core.ports import (
    InMemoryProjectRepository,
    ProjectInfo,
    ProjectRepository,
    ProjectVersionInfo,
)
from tests.contract.project_repository import ProjectRepositoryContract, a_project


class TestInMemoryRepository(ProjectRepositoryContract):
    """The shared contract, run against the in-memory implementation."""

    @pytest.fixture
    def repository(self) -> InMemoryProjectRepository:
        return InMemoryProjectRepository()


class TestProtocolConformance:
    def test_the_in_memory_repository_satisfies_the_port(self) -> None:
        repository: ProjectRepository = InMemoryProjectRepository()
        assert isinstance(repository, ProjectRepository)


class TestInMemorySpecifics:
    @pytest.mark.asyncio
    async def test_records_the_document_schema_version(self) -> None:
        info = await InMemoryProjectRepository().save(a_project())
        assert info.schema_version == a_project().schema_version

    @pytest.mark.asyncio
    async def test_two_repositories_do_not_share_a_store(self) -> None:
        """A class-level dict would make every test double in the suite the same one."""
        await InMemoryProjectRepository().save(a_project())
        assert await InMemoryProjectRepository().list_projects() == ()


class TestProjectNotFoundError:
    def test_is_a_dps_error_and_a_lookup_error(self) -> None:
        error = ProjectNotFoundError("analytics")
        assert isinstance(error, DpsError)
        assert isinstance(error, LookupError)

    def test_renders_without_the_quotes_lookup_error_would_add(self) -> None:
        assert str(ProjectNotFoundError("analytics")).startswith("No project 'analytics'")

    def test_explains_why_a_version_string_may_not_exist(self) -> None:
        assert "author's own" in str(ProjectNotFoundError("analytics", version="9.9.9"))

    def test_explains_where_version_numbers_come_from(self) -> None:
        message = str(ProjectNotFoundError("analytics", version_number=7))
        assert "assigned by the repository" in message


class TestValueTypes:
    def test_version_info_is_an_immutable_value(self) -> None:
        info = ProjectVersionInfo(
            name="analytics",
            version="0.1.0",
            schema_version=1,
            version_number=1,
            created_at=datetime.now(UTC),
        )
        with pytest.raises(AttributeError):
            info.version_number = 2  # type: ignore[misc]

    def test_project_info_is_an_immutable_value(self) -> None:
        info = ProjectInfo(
            name="analytics",
            latest_version="0.1.0",
            version_count=1,
            last_modified=datetime.now(UTC),
        )
        with pytest.raises(AttributeError):
            info.version_count = 2  # type: ignore[misc]
