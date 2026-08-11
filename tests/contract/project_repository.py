"""The behavioural contract every ``ProjectRepository`` must satisfy.

One suite, run against both implementations: the in-memory repository in the core and the
SQLAlchemy repository in ``dps-backend``. That is the point of the port - the database is an
implementation detail of persistence, not a different kind of persistence - and a contract written
once is the only way that claim stays true as either side changes.

Subclass it and supply a ``repository`` fixture. The class is deliberately not named ``Test*`` so
pytest does not collect it on its own, without a repository to run against.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest

from dps.core.errors import ProjectNotFoundError, VersionConflictError
from dps.core.model import Component, Connection, ConnectionRole, Project, StackCategory

if TYPE_CHECKING:
    from dps.core.ports import ProjectRepository

__all__ = ["ProjectRepositoryContract", "a_project"]


def a_project(name: str = "analytics", version: str = "0.1.0") -> Project:
    """A project with enough in it that a lossy round-trip would show."""
    return (
        Project(name=name, version=version, display_name="Analytics Platform")
        .with_component(
            Component(
                id="minio",
                technology="minio",
                category=StackCategory.STORAGE,
                settings={"buckets": ["raw", "curated"]},
            )
        )
        .with_component(
            Component(id="spark", technology="spark", category=StackCategory.PROCESSING)
        )
        .with_connection(Connection(source="spark", target="minio", role=ConnectionRole.WRITES_TO))
    )


class ProjectRepositoryContract:
    """Everything a repository must do, regardless of what stores the bytes."""

    # ---------------------------------------------------------------- save --

    @pytest.mark.asyncio
    async def test_the_first_save_is_version_number_one(
        self, repository: ProjectRepository
    ) -> None:
        info = await repository.save(a_project())
        assert info.version_number == 1
        assert info.name == "analytics"
        assert info.version == "0.1.0"

    @pytest.mark.asyncio
    async def test_every_save_appends_rather_than_overwriting(
        self, repository: ProjectRepository
    ) -> None:
        numbers = [(await repository.save(a_project())).version_number for _ in range(3)]
        assert numbers == [1, 2, 3]
        assert len(await repository.list_versions("analytics")) == 3

    @pytest.mark.asyncio
    async def test_the_counter_is_per_project_not_global(
        self, repository: ProjectRepository
    ) -> None:
        await repository.save(a_project("analytics"))
        assert (await repository.save(a_project("warehouse"))).version_number == 1

    @pytest.mark.asyncio
    async def test_stamps_an_aware_utc_timestamp(self, repository: ProjectRepository) -> None:
        info = await repository.save(a_project())
        assert info.created_at.tzinfo is not None
        assert info.created_at.utcoffset() == datetime.now(UTC).utcoffset()

    # ----------------------------------------------- optimistic concurrency --

    @pytest.mark.asyncio
    async def test_saving_without_an_expectation_never_conflicts(
        self, repository: ProjectRepository
    ) -> None:
        # The default is unchanged from M6: append whatever is there. A single-user caller must
        # not have to learn about concurrency to save a file.
        await repository.save(a_project())
        await repository.save(a_project())
        assert (await repository.save(a_project())).version_number == 3

    @pytest.mark.asyncio
    async def test_a_matching_expectation_appends(self, repository: ProjectRepository) -> None:
        await repository.save(a_project())
        info = await repository.save(a_project(), expected_version_number=1)
        assert info.version_number == 2

    @pytest.mark.asyncio
    async def test_a_stale_expectation_is_refused(self, repository: ProjectRepository) -> None:
        # Two authors both loaded version 1. The first saved, making 2. The second must not be
        # allowed to append work derived from 1 and silently revert them.
        await repository.save(a_project())
        await repository.save(a_project())

        with pytest.raises(VersionConflictError) as caught:
            await repository.save(a_project(), expected_version_number=1)

        assert caught.value.expected == 1
        assert caught.value.actual == 2

    @pytest.mark.asyncio
    async def test_a_refused_save_stores_nothing(self, repository: ProjectRepository) -> None:
        # The conflict must be a no-op, not a partial write.
        await repository.save(a_project())
        with pytest.raises(VersionConflictError):
            await repository.save(a_project(), expected_version_number=99)
        assert len(await repository.list_versions("analytics")) == 1

    @pytest.mark.asyncio
    async def test_expecting_zero_creates(self, repository: ProjectRepository) -> None:
        info = await repository.save(a_project(), expected_version_number=0)
        assert info.version_number == 1

    @pytest.mark.asyncio
    async def test_expecting_zero_refuses_an_existing_project(
        self, repository: ProjectRepository
    ) -> None:
        await repository.save(a_project())

        with pytest.raises(VersionConflictError) as caught:
            await repository.save(a_project(), expected_version_number=0)

        assert caught.value.expected == 0
        assert caught.value.actual == 1

    @pytest.mark.asyncio
    async def test_expecting_a_version_of_a_missing_project_conflicts(
        self, repository: ProjectRepository
    ) -> None:
        # Deleted while you were editing. Reported as a conflict against version 0 rather than
        # "not found", because what failed is the caller's expectation.
        with pytest.raises(VersionConflictError) as caught:
            await repository.save(a_project(), expected_version_number=3)

        assert caught.value.actual == 0

    @pytest.mark.asyncio
    async def test_the_conflict_says_what_to_do_about_it(
        self, repository: ProjectRepository
    ) -> None:
        # This is the one error a non-technical user meets in normal use, so it has to explain
        # itself rather than report two numbers.
        await repository.save(a_project())
        await repository.save(a_project())

        with pytest.raises(VersionConflictError) as caught:
            await repository.save(a_project(), expected_version_number=1)

        message = str(caught.value)
        assert "version 2" in message
        assert "Someone else saved" in message
        assert "Load version 2" in message

    @pytest.mark.asyncio
    async def test_retrying_against_the_reported_version_succeeds(
        self, repository: ProjectRepository
    ) -> None:
        # The recovery path the message describes has to actually work.
        await repository.save(a_project())
        await repository.save(a_project())

        with pytest.raises(VersionConflictError) as caught:
            await repository.save(a_project(), expected_version_number=1)

        info = await repository.save(a_project(), expected_version_number=caught.value.actual)
        assert info.version_number == 3

    # ---------------------------------------------------------------- load --

    @pytest.mark.asyncio
    async def test_round_trips_the_project_through_the_codec(
        self, repository: ProjectRepository
    ) -> None:
        original = a_project()
        await repository.save(original)
        assert await repository.load("analytics") == original

    @pytest.mark.asyncio
    async def test_without_a_version_loads_the_newest(self, repository: ProjectRepository) -> None:
        await repository.save(a_project(version="0.1.0"))
        await repository.save(a_project(version="0.2.0"))
        assert (await repository.load("analytics")).version == "0.2.0"

    @pytest.mark.asyncio
    async def test_finds_a_project_by_its_author_version_string(
        self, repository: ProjectRepository
    ) -> None:
        await repository.save(a_project(version="0.1.0"))
        await repository.save(a_project(version="0.2.0"))
        assert (await repository.load("analytics", "0.1.0")).version == "0.1.0"

    @pytest.mark.asyncio
    async def test_an_ambiguous_version_string_resolves_to_the_newest_match(
        self, repository: ProjectRepository
    ) -> None:
        """Nothing requires the author to bump the string, so duplicates are ordinary."""
        await repository.save(a_project(version="0.1.0"))
        await repository.save(
            a_project(version="0.1.0").with_component(
                Component(id="kafka", technology="kafka", category=StackCategory.STREAMING)
            )
        )
        assert "kafka" in (await repository.load("analytics", "0.1.0")).graph.node_ids

    @pytest.mark.asyncio
    async def test_an_unknown_project_is_reported_as_such(
        self, repository: ProjectRepository
    ) -> None:
        with pytest.raises(ProjectNotFoundError) as caught:
            await repository.load("nope")
        assert caught.value.name == "nope"

    @pytest.mark.asyncio
    async def test_an_unknown_version_names_the_version(
        self, repository: ProjectRepository
    ) -> None:
        await repository.save(a_project(version="0.1.0"))
        with pytest.raises(ProjectNotFoundError) as caught:
            await repository.load("analytics", "9.9.9")
        assert caught.value.version == "9.9.9"

    @pytest.mark.asyncio
    async def test_a_version_asked_of_an_unknown_project_still_names_the_version(
        self, repository: ProjectRepository
    ) -> None:
        """Widening the miss to 'no such project' would lose what the caller asked for."""
        with pytest.raises(ProjectNotFoundError) as caught:
            await repository.load("nope", "0.1.0")
        assert caught.value.version == "0.1.0"

    # -------------------------------------------------------- load_version --

    @pytest.mark.asyncio
    async def test_addresses_one_exact_version(self, repository: ProjectRepository) -> None:
        await repository.save(a_project(version="0.1.0"))
        await repository.save(a_project(version="0.2.0"))
        assert (await repository.load_version("analytics", 1)).version == "0.1.0"
        assert (await repository.load_version("analytics", 2)).version == "0.2.0"

    @pytest.mark.asyncio
    async def test_supports_rollback_as_an_append(self, repository: ProjectRepository) -> None:
        """ADR-0012's rollback story: revert to N by loading N and saving it as the newest."""
        await repository.save(a_project(version="0.1.0"))
        await repository.save(a_project(version="0.2.0"))

        info = await repository.save(await repository.load_version("analytics", 1))

        assert info.version_number == 3
        assert (await repository.load("analytics")).version == "0.1.0"
        assert len(await repository.list_versions("analytics")) == 3

    @pytest.mark.asyncio
    @pytest.mark.parametrize("version_number", [0, -1, 2])
    async def test_rejects_a_number_outside_the_stored_range(
        self, repository: ProjectRepository, version_number: int
    ) -> None:
        await repository.save(a_project())
        with pytest.raises(ProjectNotFoundError) as caught:
            await repository.load_version("analytics", version_number)
        assert caught.value.version_number == version_number

    # -------------------------------------------------------------- lists --

    @pytest.mark.asyncio
    async def test_lists_versions_newest_first(self, repository: ProjectRepository) -> None:
        for version in ("0.1.0", "0.2.0", "0.3.0"):
            await repository.save(a_project(version=version))
        versions = await repository.list_versions("analytics")
        assert [info.version for info in versions] == ["0.3.0", "0.2.0", "0.1.0"]
        assert [info.version_number for info in versions] == [3, 2, 1]

    @pytest.mark.asyncio
    async def test_listing_versions_of_an_unknown_project_raises(
        self, repository: ProjectRepository
    ) -> None:
        with pytest.raises(ProjectNotFoundError):
            await repository.list_versions("nope")

    @pytest.mark.asyncio
    async def test_an_empty_repository_lists_no_projects(
        self, repository: ProjectRepository
    ) -> None:
        assert await repository.list_projects() == ()

    @pytest.mark.asyncio
    async def test_summarises_each_project_ordered_by_name(
        self, repository: ProjectRepository
    ) -> None:
        await repository.save(a_project("warehouse"))
        await repository.save(a_project("analytics", version="0.1.0"))
        await repository.save(a_project("analytics", version="0.2.0"))

        summaries = await repository.list_projects()

        assert [summary.name for summary in summaries] == ["analytics", "warehouse"]
        assert summaries[0].version_count == 2
        assert summaries[0].latest_version == "0.2.0"
        assert summaries[1].version_count == 1

    # ------------------------------------------------------------- delete --

    @pytest.mark.asyncio
    async def test_delete_removes_the_project_and_every_version(
        self, repository: ProjectRepository
    ) -> None:
        await repository.save(a_project())
        await repository.save(a_project(version="0.2.0"))

        await repository.delete("analytics")

        assert await repository.list_projects() == ()
        with pytest.raises(ProjectNotFoundError):
            await repository.load("analytics")

    @pytest.mark.asyncio
    async def test_delete_leaves_other_projects_alone(self, repository: ProjectRepository) -> None:
        await repository.save(a_project("analytics"))
        await repository.save(a_project("warehouse"))

        await repository.delete("analytics")

        assert [summary.name for summary in await repository.list_projects()] == ["warehouse"]

    @pytest.mark.asyncio
    async def test_deleting_an_unknown_project_raises(self, repository: ProjectRepository) -> None:
        with pytest.raises(ProjectNotFoundError):
            await repository.delete("nope")

    @pytest.mark.asyncio
    async def test_a_deleted_name_starts_counting_again(
        self, repository: ProjectRepository
    ) -> None:
        """Version numbers belong to a stored project, and deleting removes the project."""
        await repository.save(a_project())
        await repository.delete("analytics")
        assert (await repository.save(a_project())).version_number == 1
