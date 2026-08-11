"""Error hierarchy for the DPS core.

Every DPS error is expected to explain *why* something is wrong, not merely that it is.
That obligation comes from the product charter: the validation engine must be able to teach
a user what is wrong with their architecture. Errors therefore carry structured attributes
alongside a human-readable message, so that a UI can render them richly and a CLI can print
them plainly.

Some errors deliberately inherit from a builtin as well as from :class:`DpsError`:

* Errors raised inside Pydantic validators inherit :class:`ValueError`, because Pydantic only
  wraps ``ValueError`` and ``AssertionError`` into a ``ValidationError``. This preserves the
  explanatory message while keeping the familiar Pydantic failure mode at the boundary.
* Lookup failures inherit :class:`LookupError`, so ordinary ``except LookupError`` code works.
"""

from __future__ import annotations

__all__ = [
    "ComponentNotFoundError",
    "CyclicDependencyError",
    "DpsError",
    "DuplicateComponentIdError",
    "DuplicateConnectionError",
    "DuplicateEnvironmentError",
    "DuplicateNameError",
    "ProjectDecodeError",
    "ProjectModelError",
    "ProjectNotFoundError",
    "SelfConnectionError",
    "SerializationError",
    "UnknownComponentReferenceError",
    "UnsupportedSchemaVersionError",
    "VersionConflictError",
]


class DpsError(Exception):
    """Base class for every error raised by DPS."""


class ProjectModelError(DpsError, ValueError):
    """A project model invariant was violated.

    Inherits :class:`ValueError` so that Pydantic wraps it into a ``ValidationError`` when it is
    raised from within a validator, preserving the explanatory message.
    """


class DuplicateComponentIdError(ProjectModelError):
    """Two components in the same project share an identifier."""

    def __init__(self, component_id: str) -> None:
        self.component_id = component_id
        super().__init__(
            f"Duplicate component id {component_id!r}. Component ids are the primary key of the "
            f"project model: connections, environments and generated artifacts all refer to "
            f"components by id, so two components cannot share one."
        )


class DuplicateConnectionError(ProjectModelError):
    """The same (source, target, role) edge was declared more than once."""

    def __init__(self, source: str, target: str, role: str) -> None:
        self.source = source
        self.target = target
        self.role = role
        super().__init__(
            f"Duplicate connection {source!r} --{role}--> {target!r}. A connection describes a "
            f"relationship, not an event; declaring the same relationship twice carries no extra "
            f"meaning and would double-count the edge in generated diagrams and startup ordering."
        )


class DuplicateNameError(ProjectModelError):
    """A collection that requires unique names contains a repeat."""

    def __init__(self, kind: str, name: str, owner: str) -> None:
        self.kind = kind
        self.name = name
        self.owner = owner
        super().__init__(
            f"Duplicate {kind} name {name!r} on {owner!r}. {kind.capitalize()} names are used as "
            f"keys when generating artifacts, so they must be unique within their owner."
        )


class DuplicateEnvironmentError(ProjectModelError):
    """Two environments in the same project share a name."""

    def __init__(self, name: str) -> None:
        self.name = name
        super().__init__(
            f"Duplicate environment name {name!r}. Environments are selected by name when "
            f"generating and deploying artifacts, so names must be unique within a project."
        )


class UnknownComponentReferenceError(ProjectModelError):
    """A connection refers to a component that the project does not contain."""

    def __init__(self, component_id: str, referenced_by: str) -> None:
        self.component_id = component_id
        self.referenced_by = referenced_by
        super().__init__(
            f"{referenced_by} refers to unknown component {component_id!r}. The project model is "
            f"self-contained by design: every reference must resolve inside the same project, "
            f"otherwise generators would emit artifacts for services that do not exist."
        )


class SelfConnectionError(ProjectModelError):
    """A connection has the same component as source and target."""

    def __init__(self, component_id: str) -> None:
        self.component_id = component_id
        super().__init__(
            f"Component {component_id!r} cannot connect to itself. A self-edge would make the "
            f"component depend on its own availability, which has no valid startup ordering."
        )


class CyclicDependencyError(ProjectModelError):
    """The dependency graph contains at least one cycle, so it cannot be ordered."""

    def __init__(self, cycle: tuple[str, ...]) -> None:
        self.cycle = cycle
        rendered = " -> ".join(cycle) if cycle else "<unknown>"
        super().__init__(
            f"Cyclic dependency detected among components: {rendered}. Startup order is derived "
            f"from the dependency graph, and a cycle means no component in it can start first. "
            f"Break the cycle by removing a connection or by introducing an intermediary."
        )


class ComponentNotFoundError(DpsError, LookupError):
    """A component was requested by id but the project does not contain it."""

    def __init__(self, component_id: str, available: tuple[str, ...] = ()) -> None:
        self.component_id = component_id
        self.available = available
        known = ", ".join(available) if available else "none"
        super().__init__(
            f"No component with id {component_id!r} in this project. Known component ids: {known}."
        )

    def __str__(self) -> str:
        # LookupError.__str__ would render the message with surrounding quotes.
        return str(self.args[0])


class ProjectNotFoundError(DpsError, LookupError):
    """A project, or a requested version of one, is not in the repository."""

    def __init__(
        self,
        name: str,
        version: str | None = None,
        version_number: int | None = None,
    ) -> None:
        self.name = name
        self.version = version
        self.version_number = version_number
        if version_number is not None:
            what = f"version number {version_number} of project {name!r}"
            why = (
                "Version numbers are assigned by the repository and are contiguous from 1; "
                "list_versions reports the ones that exist."
            )
        elif version is not None:
            what = f"version {version!r} of project {name!r}"
            why = (
                "The version string is the author's own (Project.version), not the repository's "
                "counter, so it exists only if some save carried it."
            )
        else:
            what = f"project {name!r}"
            why = (
                "Projects are addressed by their slug name, which is assigned on the first save "
                "and never changes; list_projects reports the ones that exist."
            )
        super().__init__(f"No {what} in this repository. {why}")

    def __str__(self) -> str:
        # LookupError.__str__ would render the message with surrounding quotes.
        return str(self.args[0])


class VersionConflictError(DpsError):
    """A save expected the project to be at one version, and it was at another.

    Raised only when a caller supplied ``expected_version_number``. Without one, saving appends
    unconditionally and this never fires (ADR-0016).

    Attributes:
        name: The project the save was for.
        expected: The version number the caller believed was newest.
        actual: The version number that is actually newest. ``0`` when the project does not exist.
    """

    def __init__(self, name: str, expected: int, actual: int) -> None:
        self.name = name
        self.expected = expected
        self.actual = actual

        if expected == 0:
            what = (
                f"Project {name!r} already exists and is at version {actual}, but this save "
                f"expected to create it."
            )
            why = (
                "Saving now would append to a project someone else started rather than creating "
                "your own."
            )
            remedy = f"Load version {actual} to see what is there, or save under another name."
        elif actual == 0:
            what = (
                f"Project {name!r} does not exist, but this save expected it at version {expected}."
            )
            why = "It was deleted while you were editing, so there is no version to append to."
            remedy = "Save without an expectation to recreate it."
        else:
            what = (
                f"Project {name!r} is at version {actual}, not the version {expected} this save "
                f"expected."
            )
            why = (
                "Someone else saved while you were editing, so saving now would append work "
                "derived from an older version and silently revert theirs."
            )
            remedy = f"Load version {actual}, reapply your change, and save again."

        super().__init__(f"{what} {why} {remedy}")


class SerializationError(DpsError):
    """A project could not be read from or written to its serialized form."""


class UnsupportedSchemaVersionError(SerializationError):
    """A serialized project declares a schema version this build cannot read."""

    def __init__(self, found: int, supported: int) -> None:
        self.found = found
        self.supported = supported
        if found > supported:
            reason = (
                "This file was written by a newer version of DPS. Upgrade DPS to read it; "
                "downgrading the file by hand risks silently dropping fields."
            )
        else:
            reason = (
                "No migration is registered from that version to the current one, so the file "
                "cannot be upgraded automatically."
            )
        super().__init__(
            f"Unsupported project schema_version {found} (this build supports {supported}). "
            f"{reason}"
        )


class ProjectDecodeError(SerializationError):
    """A serialized project was structurally unreadable."""

    def __init__(self, detail: str) -> None:
        self.detail = detail
        super().__init__(
            f"Could not decode project document: {detail}. A DPS project file must be a YAML or "
            f"JSON mapping at the top level, as produced by dps.core.serialization.dump_project."
        )
