"""Tests for ``dps projects``.

Hermetic: every test injects an ``InMemoryProjectRepository``, so nothing here needs a database
or cares what is installed on the machine running it - the same seam, and the same reason, as the
injected registry the other CLI tests use.
"""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING

import pytest

from dps.cli.main import main
from dps.core.model import Component, Project, StackCategory
from dps.core.ports import InMemoryProjectRepository, ProjectVersionInfo
from dps.core.serialization import save_project
from tests.contract.project_repository import a_project

if TYPE_CHECKING:
    from pathlib import Path


# Every test here is synchronous, and has to be: `main` owns the event loop (it is where the one
# `asyncio.run` lives), and `asyncio.run` cannot be called from inside a running loop. Setup that
# needs the async repository directly goes through these two helpers instead.


def store(repository: InMemoryProjectRepository, project: Project) -> ProjectVersionInfo:
    return asyncio.run(repository.save(project))


def versions_of(repository: InMemoryProjectRepository, name: str) -> tuple[ProjectVersionInfo, ...]:
    return asyncio.run(repository.list_versions(name))


@pytest.fixture
def repository() -> InMemoryProjectRepository:
    return InMemoryProjectRepository()


@pytest.fixture
def project_file(tmp_path: Path) -> Path:
    path = tmp_path / "dps.project.yaml"
    save_project(a_project(), path)
    return path


class TestSave:
    def test_stores_a_project_and_reports_the_version(
        self,
        repository: InMemoryProjectRepository,
        project_file: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        assert main(["projects", "save", str(project_file)], repository=repository) == 0
        assert "saved 'analytics' as version 1 (0.1.0)" in capsys.readouterr().out

    def test_a_second_save_appends(
        self,
        repository: InMemoryProjectRepository,
        project_file: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        main(["projects", "save", str(project_file)], repository=repository)
        capsys.readouterr()
        main(["projects", "save", str(project_file)], repository=repository)
        assert "version 2" in capsys.readouterr().out

    def test_a_missing_file_is_reported_not_raised(
        self,
        repository: InMemoryProjectRepository,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        code = main(["projects", "save", str(tmp_path / "nope.yaml")], repository=repository)
        assert code == 1
        assert "no project file at" in capsys.readouterr().err

    def test_the_default_path_suggests_creating_one(
        self,
        repository: InMemoryProjectRepository,
        tmp_path: Path,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        monkeypatch.chdir(tmp_path)
        assert main(["projects", "save"], repository=repository) == 1
        assert "dps.project.yaml" in capsys.readouterr().err

    def test_an_unreadable_project_is_reported(
        self,
        repository: InMemoryProjectRepository,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        broken = tmp_path / "broken.yaml"
        broken.write_text("this: is not: a project\n", encoding="utf-8")
        assert main(["projects", "save", str(broken)], repository=repository) == 1
        assert "could not read" in capsys.readouterr().err

    def test_a_project_with_validation_errors_still_saves(
        self,
        repository: InMemoryProjectRepository,
        project_file: Path,
    ) -> None:
        """Unlike generate. Saving work in progress is legitimate; generating from it is not."""
        assert main(["projects", "save", str(project_file)], repository=repository) == 0


class TestList:
    def test_an_empty_store_says_so(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["projects", "list"], repository=repository) == 0
        assert "No projects stored." in capsys.readouterr().out

    def test_summarises_each_project(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store(repository, a_project("analytics", "0.1.0"))
        store(repository, a_project("analytics", "0.2.0"))
        store(repository, a_project("warehouse"))

        assert main(["projects", "list"], repository=repository) == 0

        out = capsys.readouterr().out
        assert "analytics" in out
        assert "2 versions" in out
        assert "latest 0.2.0" in out
        assert "1 version " in out  # singular, not "1 versions"


class TestVersions:
    def test_lists_newest_first_with_both_numbers(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store(repository, a_project(version="0.1.0"))
        store(repository, a_project(version="0.2.0"))

        assert main(["projects", "versions", "analytics"], repository=repository) == 0

        lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
        assert lines[0] == "analytics"
        assert lines[1].split()[:2] == ["2", "0.2.0"]
        assert lines[2].split()[:2] == ["1", "0.1.0"]

    def test_an_unknown_project_is_an_error_with_a_reason(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["projects", "versions", "nope"], repository=repository) == 1
        assert "No project 'nope'" in capsys.readouterr().err


class TestLoad:
    def test_writes_yaml_to_stdout_by_default(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Stdout so it composes, and so it cannot clobber a file by accident."""
        store(repository, a_project())
        assert main(["projects", "load", "analytics"], repository=repository) == 0
        out = capsys.readouterr().out
        assert "name: analytics" in out
        assert "schema_version:" in out

    def test_writes_to_a_file_with_output(
        self, repository: InMemoryProjectRepository, tmp_path: Path
    ) -> None:
        store(repository, a_project())
        destination = tmp_path / "nested" / "restored.yaml"

        code = main(
            ["projects", "load", "analytics", "-o", str(destination)], repository=repository
        )

        assert code == 0
        assert "name: analytics" in destination.read_text(encoding="utf-8")

    def test_loads_the_newest_by_default(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store(repository, a_project(version="0.1.0"))
        store(repository, a_project(version="0.2.0"))
        main(["projects", "load", "analytics"], repository=repository)
        assert "version: 0.2.0" in capsys.readouterr().out

    def test_version_selects_by_the_author_string(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        # Both non-default: the codec omits defaults, so a project at 0.1.0 has no version line
        # to assert on at all.
        store(repository, a_project(version="0.2.0"))
        store(repository, a_project(version="0.3.0"))
        main(["projects", "load", "analytics", "--version", "0.2.0"], repository=repository)
        assert "version: 0.2.0" in capsys.readouterr().out

    def test_version_number_selects_exactly_one(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """Two versions sharing one author string: only the counter can tell them apart."""
        store(repository, a_project(version="0.2.0"))
        store(
            repository,
            a_project(version="0.2.0").with_component(
                Component(id="kafka", technology="kafka", category=StackCategory.STREAMING)
            ),
        )

        main(["projects", "load", "analytics", "--version-number", "1"], repository=repository)

        out = capsys.readouterr().out
        assert "version: 0.2.0" in out
        assert "kafka" not in out

    def test_the_two_selectors_are_mutually_exclusive(
        self, repository: InMemoryProjectRepository
    ) -> None:
        """Accepting both would mean silently preferring one over what was also asked for."""
        with pytest.raises(SystemExit):
            main(
                ["projects", "load", "a", "--version", "0.1.0", "--version-number", "1"],
                repository=repository,
            )

    def test_an_unknown_project_explains_itself(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["projects", "load", "nope"], repository=repository) == 1
        assert "No project 'nope'" in capsys.readouterr().err

    def test_an_unknown_version_number_explains_where_numbers_come_from(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store(repository, a_project())
        code = main(
            ["projects", "load", "analytics", "--version-number", "9"], repository=repository
        )
        assert code == 1
        assert "assigned by the repository" in capsys.readouterr().err


class TestRoundTrip:
    def test_save_then_load_reproduces_the_file(
        self,
        repository: InMemoryProjectRepository,
        project_file: Path,
        tmp_path: Path,
    ) -> None:
        """The store is not a lossy cache: what goes in is what comes back."""
        main(["projects", "save", str(project_file)], repository=repository)
        restored = tmp_path / "restored.yaml"
        main(["projects", "load", "analytics", "-o", str(restored)], repository=repository)

        assert restored.read_text(encoding="utf-8") == project_file.read_text(encoding="utf-8")

    def test_rollback_is_an_append(
        self,
        repository: InMemoryProjectRepository,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        """ADR-0012's rollback story, driven entirely through the CLI."""
        store(repository, a_project(version="0.1.0"))
        store(repository, a_project(version="0.2.0"))

        rollback = tmp_path / "rollback.yaml"
        main(
            ["projects", "load", "analytics", "--version-number", "1", "-o", str(rollback)],
            repository=repository,
        )
        capsys.readouterr()
        main(["projects", "save", str(rollback)], repository=repository)

        assert "version 3 (0.1.0)" in capsys.readouterr().out
        assert len(versions_of(repository, "analytics")) == 3


class TestDelete:
    def test_removes_the_project_with_yes(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store(repository, a_project())
        assert main(["projects", "delete", "analytics", "--yes"], repository=repository) == 0
        assert "deleted 'analytics'" in capsys.readouterr().out
        assert asyncio.run(repository.list_projects()) == ()

    def test_refuses_without_yes_and_says_what_would_be_lost(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        store(repository, a_project())
        store(repository, a_project())

        assert main(["projects", "delete", "analytics"], repository=repository) == 1

        err = capsys.readouterr().err
        assert "--yes" in err
        assert "2 versions" in err
        assert "no undo" in err
        assert len(versions_of(repository, "analytics")) == 2

    def test_deleting_an_unknown_project_is_an_error(
        self, repository: InMemoryProjectRepository, capsys: pytest.CaptureFixture[str]
    ) -> None:
        assert main(["projects", "delete", "nope", "--yes"], repository=repository) == 1
        assert "No project 'nope'" in capsys.readouterr().err


class TestDatabaseConfiguration:
    def test_no_url_configured_is_refused_with_a_remedy(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        """No injected repository, so this exercises the real resolution path."""
        monkeypatch.delenv("DPS_DATABASE_URL", raising=False)
        assert main(["projects", "list"]) == 1
        err = capsys.readouterr().err
        assert "no project store configured" in err
        assert "DPS_DATABASE_URL" in err

    def test_a_synchronous_url_is_refused_before_connecting(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.delenv("DPS_DATABASE_URL", raising=False)
        code = main(["projects", "--database-url", "postgresql://localhost/dps", "list"])
        assert code == 1
        assert "names no async driver" in capsys.readouterr().err

    def test_the_flag_overrides_the_environment(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        monkeypatch.setenv("DPS_DATABASE_URL", "postgresql+asyncpg://localhost/from-env")
        code = main(["projects", "--database-url", "postgresql://localhost/from-flag", "list"])
        assert code == 1
        assert "from-flag" in capsys.readouterr().err


class TestExpectVersion:
    """``--expect-version`` turns a save into a compare-and-swap (ADR-0016)."""

    def test_a_matching_expectation_saves(
        self,
        repository: InMemoryProjectRepository,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        store(repository, a_project())
        path = tmp_path / "p.yaml"
        save_project(a_project(), path)

        assert (
            main(["projects", "save", str(path), "--expect-version", "1"], repository=repository)
            == 0
        )
        assert "version 2" in capsys.readouterr().out

    def test_a_stale_expectation_exits_1_and_says_what_to_load(
        self,
        repository: InMemoryProjectRepository,
        tmp_path: Path,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        store(repository, a_project())
        store(repository, a_project())
        path = tmp_path / "p.yaml"
        save_project(a_project(), path)

        assert (
            main(["projects", "save", str(path), "--expect-version", "1"], repository=repository)
            == 1
        )
        err = capsys.readouterr().err
        assert "Someone else saved" in err
        assert "Load version 2" in err
        # And nothing was written.
        assert len(versions_of(repository, "analytics")) == 2

    def test_expecting_zero_requires_a_new_project(
        self, repository: InMemoryProjectRepository, tmp_path: Path
    ) -> None:
        path = tmp_path / "p.yaml"
        save_project(a_project(), path)

        assert (
            main(["projects", "save", str(path), "--expect-version", "0"], repository=repository)
            == 0
        )
        assert (
            main(["projects", "save", str(path), "--expect-version", "0"], repository=repository)
            == 1
        )

    def test_without_the_flag_a_save_still_appends(
        self, repository: InMemoryProjectRepository, tmp_path: Path
    ) -> None:
        # The default has to stay unconditional: a single author saving a file must not have to
        # learn about concurrency.
        store(repository, a_project())
        path = tmp_path / "p.yaml"
        save_project(a_project(), path)

        assert main(["projects", "save", str(path)], repository=repository) == 0
        assert len(versions_of(repository, "analytics")) == 2
