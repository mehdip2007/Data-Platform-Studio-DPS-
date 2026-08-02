"""The Canonical Project Model: the single source of truth for a data platform.

Everything downstream - validation, recommendation, artifact generation, deployment, and both
the Wizard and the Canvas - reads from a :class:`Project` and nothing else. Nothing bypasses it.

The model is immutable, so "editing" a project means deriving a new one. The ``with_*`` methods
here are the vocabulary for that: each returns a new :class:`Project` and revalidates every
invariant, which is what makes it safe for the recommendation engine (and later the AI advisor)
to propose changes as ordinary values that can be diffed, reviewed, and discarded.
"""

from __future__ import annotations

from typing import Self

from pydantic import Field, model_validator

from dps.core.errors import (
    ComponentNotFoundError,
    DuplicateComponentIdError,
    DuplicateConnectionError,
    DuplicateEnvironmentError,
    UnknownComponentReferenceError,
    UnsupportedSchemaVersionError,
)
from dps.core.model.base import DpsModel
from dps.core.model.component import Component
from dps.core.model.connection import Connection
from dps.core.model.enums import StackCategory
from dps.core.model.environment import Environment
from dps.core.model.graph import ProjectGraph
from dps.core.model.primitives import ComponentId, ImmutableMapping, SettingsMapping, Slug

__all__ = ["SCHEMA_VERSION", "Project"]

#: Version of the on-disk project document format. Bumped only for a breaking change, and always
#: together with a migration in :mod:`dps.core.serialization.migrations`. See ADR-0004.
SCHEMA_VERSION = 1


class Project(DpsModel):
    """A complete data platform architecture."""

    schema_version: int = Field(
        default=SCHEMA_VERSION,
        description="Document format version. Older documents are upgraded on load; see "
        "dps.core.serialization.migrations.",
    )
    name: Slug = Field(description="Machine name of the project; used as the artifact root.")
    display_name: str = Field(default="", description="Human-facing title.")
    description: str = Field(default="", description="What this platform is for.")
    version: str = Field(
        default="0.1.0",
        min_length=1,
        description="The user's own version for this architecture, independent of schema_version.",
    )
    components: tuple[Component, ...] = ()
    connections: tuple[Connection, ...] = ()
    environments: tuple[Environment, ...] = ()
    metadata: SettingsMapping = Field(
        default_factory=ImmutableMapping,
        description="Free-form project annotations. Not interpreted by the core.",
    )

    # -- invariants ---------------------------------------------------------------------------

    @model_validator(mode="after")
    def _check_invariants(self) -> Self:
        """Enforce every invariant the rest of the system is allowed to assume.

        These run on construction *and* on every ``with_*`` derivation, so an invalid project
        cannot exist even transiently.

        Raises:
            UnsupportedSchemaVersionError: If the document format version is not the one this
                build understands. Unlike the other invariant failures this one is not wrapped
                into a ``ValidationError``, because it is a statement about the file format
                rather than about the architecture, and callers handle it differently.
        """
        if self.schema_version != SCHEMA_VERSION:
            raise UnsupportedSchemaVersionError(self.schema_version, SCHEMA_VERSION)

        known: set[ComponentId] = set()
        for component in self.components:
            if component.id in known:
                raise DuplicateComponentIdError(component.id)
            known.add(component.id)

        seen_edges: set[tuple[str, str, str]] = set()
        for connection in self.connections:
            label = (
                f"Connection {connection.source!r} --{connection.role.value}--> "
                f"{connection.target!r}"
            )
            if connection.source not in known:
                raise UnknownComponentReferenceError(connection.source, label)
            if connection.target not in known:
                raise UnknownComponentReferenceError(connection.target, label)
            if connection.key in seen_edges:
                raise DuplicateConnectionError(
                    connection.source, connection.target, connection.role.value
                )
            seen_edges.add(connection.key)

        seen_environments: set[str] = set()
        for environment in self.environments:
            if environment.name in seen_environments:
                raise DuplicateEnvironmentError(environment.name)
            seen_environments.add(environment.name)

        return self

    # -- queries ------------------------------------------------------------------------------

    @property
    def label(self) -> str:
        """The name to show a user: ``display_name`` when set, otherwise the project name."""
        return self.display_name or self.name

    @property
    def component_ids(self) -> tuple[ComponentId, ...]:
        """Ids of every component, in declaration order."""
        return tuple(component.id for component in self.components)

    @property
    def graph(self) -> ProjectGraph:
        """A freshly derived topology view.

        Built on each access rather than cached, so it can never be stale with respect to the
        project it describes.
        """
        return ProjectGraph(self.components, self.connections)

    def has_component(self, component_id: ComponentId) -> bool:
        """Whether a component with this id exists.

        Args:
            component_id: The id to look for.

        Returns:
            True if the project contains a component with that id.
        """
        return any(component.id == component_id for component in self.components)

    def component(self, component_id: ComponentId) -> Component:
        """Look a component up by id.

        Args:
            component_id: The id to look for.

        Returns:
            The matching component.

        Raises:
            ComponentNotFoundError: If no component has that id. The error lists the ids that
                do exist, because the usual cause is a typo.
        """
        for component in self.components:
            if component.id == component_id:
                return component
        raise ComponentNotFoundError(component_id, self.component_ids)

    def components_in(self, category: StackCategory) -> tuple[Component, ...]:
        """Every component belonging to a stack category.

        Args:
            category: The category to filter by.

        Returns:
            Matching components in declaration order.
        """
        return tuple(component for component in self.components if component.category == category)

    def connections_from(self, component_id: ComponentId) -> tuple[Connection, ...]:
        """Connections where ``component_id`` is the user.

        Args:
            component_id: The source component id.

        Returns:
            Matching connections in declaration order.
        """
        return tuple(
            connection for connection in self.connections if connection.source == component_id
        )

    def connections_to(self, component_id: ComponentId) -> tuple[Connection, ...]:
        """Connections where ``component_id`` is the one being used.

        Args:
            component_id: The target component id.

        Returns:
            Matching connections in declaration order.
        """
        return tuple(
            connection for connection in self.connections if connection.target == component_id
        )

    def environment(self, name: str) -> Environment:
        """Look an environment up by name.

        Args:
            name: The environment name.

        Returns:
            The matching environment.

        Raises:
            KeyError: If no environment has that name.
        """
        for environment in self.environments:
            if environment.name == name:
                return environment
        known = ", ".join(env.name for env in self.environments) or "none"
        raise KeyError(f"No environment named {name!r} in this project. Known: {known}.")

    # -- derivations --------------------------------------------------------------------------

    def _derive(self, **updates: object) -> Self:
        """Return a fully validated project with some fields replaced.

        ``model_copy(update=...)`` deliberately skips validation, which is exactly wrong for a
        model whose invariants span fields: it would happily produce a project with a dangling
        connection. Every derivation therefore routes through ``model_validate`` instead, so a
        derived project is held to the same standard as a constructed one.
        """
        return type(self).model_validate(dict(self) | updates)

    def with_component(self, component: Component) -> Self:
        """Return a new project with ``component`` appended.

        Args:
            component: The component to add.

        Returns:
            A new project. The receiver is unchanged.

        Raises:
            pydantic.ValidationError: Wrapping a ``DuplicateComponentIdError`` if the id is
                already taken.
        """
        return self._derive(components=(*self.components, component))

    def with_updated_component(self, component: Component) -> Self:
        """Return a new project with the component of the same id replaced.

        Args:
            component: The replacement, carrying the id of the component to replace.

        Returns:
            A new project. The receiver is unchanged.

        Raises:
            ComponentNotFoundError: If no component currently has that id.
        """
        if not self.has_component(component.id):
            raise ComponentNotFoundError(component.id, self.component_ids)
        updated = tuple(
            component if existing.id == component.id else existing for existing in self.components
        )
        return self._derive(components=updated)

    def without_component(self, component_id: ComponentId) -> Self:
        """Return a new project with a component and every connection touching it removed.

        Connections are removed alongside the component rather than left dangling: a project
        with an unresolvable reference is not a valid project, so removal has to be atomic.

        Args:
            component_id: The component to remove.

        Returns:
            A new project. The receiver is unchanged.

        Raises:
            ComponentNotFoundError: If no component has that id.
        """
        if not self.has_component(component_id):
            raise ComponentNotFoundError(component_id, self.component_ids)
        return self._derive(
            components=tuple(
                component for component in self.components if component.id != component_id
            ),
            connections=tuple(
                connection
                for connection in self.connections
                if component_id not in (connection.source, connection.target)
            ),
        )

    def with_connection(self, connection: Connection) -> Self:
        """Return a new project with ``connection`` appended.

        Args:
            connection: The edge to add.

        Returns:
            A new project. The receiver is unchanged.

        Raises:
            pydantic.ValidationError: Wrapping an ``UnknownComponentReferenceError`` if either
                endpoint is missing, or a ``DuplicateConnectionError`` if the edge already exists.
        """
        return self._derive(connections=(*self.connections, connection))

    def without_connection(self, connection: Connection) -> Self:
        """Return a new project with every edge matching ``connection``'s key removed.

        Args:
            connection: An edge carrying the source, target and role to remove.

        Returns:
            A new project. The receiver is unchanged. Removing an absent edge is a no-op, because
            the caller's intent - "this edge should not be here" - is already satisfied.
        """
        return self._derive(
            connections=tuple(
                existing for existing in self.connections if existing.key != connection.key
            )
        )

    def with_environment(self, environment: Environment) -> Self:
        """Return a new project with ``environment`` appended.

        Args:
            environment: The environment to add.

        Returns:
            A new project. The receiver is unchanged.

        Raises:
            pydantic.ValidationError: Wrapping a ``DuplicateEnvironmentError`` if the name is
                already taken.
        """
        return self._derive(environments=(*self.environments, environment))

    def without_environment(self, name: str) -> Self:
        """Return a new project with the named environment removed.

        Args:
            name: The environment name.

        Returns:
            A new project. The receiver is unchanged. Removing an absent environment is a no-op.
        """
        return self._derive(
            environments=tuple(env for env in self.environments if env.name != name)
        )
