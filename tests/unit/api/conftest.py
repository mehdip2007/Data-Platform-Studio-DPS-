"""Shared fixtures for the endpoint tests.

Hermetic by construction: every client injects an ``InMemoryProjectRepository`` and an explicit
registry, so nothing here opens a database connection, walks the plugin path, or binds a port.
That is the whole point of ``create_app``'s two keyword arguments.

The tests are synchronous even though half the API is ``async``. ``TestClient`` drives the ASGI
app in-process and owns the event loop itself, so a test that declared itself async would be
fighting it for control - the same constraint, for the same reason, as the CLI's tests.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient

from dps.api import create_app
from dps.core.ports import InMemoryProjectRepository
from dps.core.serialization import project_to_document
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import FilesystemSource
from tests.contract.project_repository import a_project

if TYPE_CHECKING:
    from collections.abc import Iterator

    from dps.core.model import Project

__all__ = ["a_project", "document_of"]

#: The one plugin the generation tests need. Checked in, so these tests do not depend on what
#: happens to be installed.
PLUGINS_DIR = "plugins"


def document_of(project: Project) -> dict[str, Any]:
    """The canonical document for a project - what a client would actually send."""
    return project_to_document(project)


def empty_registry() -> Registry:
    """A registry that discovers nothing, so `technology.unknown` fires for every component."""
    return Registry(sources=[])


def real_registry() -> Registry:
    """A registry over the checked-in plugins, for the tests that need a real template."""
    return Registry(sources=[FilesystemSource([Path(PLUGINS_DIR)], use_defaults=False)])


@pytest.fixture
def repository() -> InMemoryProjectRepository:
    return InMemoryProjectRepository()


@pytest.fixture
def client(repository: InMemoryProjectRepository) -> Iterator[TestClient]:
    """A client over an empty store and no plugins."""
    with TestClient(create_app(repository=repository, registry=empty_registry())) as test_client:
        yield test_client


@pytest.fixture
def plugin_client(repository: InMemoryProjectRepository) -> Iterator[TestClient]:
    """A client whose registry sees the checked-in plugins."""
    with TestClient(create_app(repository=repository, registry=real_registry())) as test_client:
        yield test_client


@pytest.fixture
def storeless_client() -> Iterator[TestClient]:
    """A client with no project store, for the 503 path.

    ``configure_repository=False`` rather than unsetting ``$DPS_DATABASE_URL``: the variable may
    legitimately be set on the machine running the suite, and a test that mutated the environment
    to prove a point would be a test that changes the environment for everything after it.
    """
    app = create_app(registry=empty_registry(), configure_repository=False)
    with TestClient(app) as test_client:
        yield test_client
