"""What a suggestion is: a small object that applies exactly one project derivation.

No generic patch format (ADR-0010). ``apply`` calls one of ``Project``'s own ``with_*`` methods -
the model's own edit vocabulary (ADR-0003) - which is what its docstring means by "safe for the
recommendation engine ... to propose changes as ordinary values that can be diffed, reviewed, and
discarded".
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from dps.core.model.connection import Connection
    from dps.core.model.project import Project

__all__ = ["AddConnection", "Suggestion", "UpdateComponentTechnology"]


@runtime_checkable
class Suggestion(Protocol):
    """One proposed change to a project, safe to apply on its own.

    Structurally typed rather than a shared base class, for the same reason
    :class:`dps.validation.rule.Rule` is: a frozen dataclass can implement it directly, and two
    unrelated suggestion shapes need not share an inheritance hierarchy to both qualify.
    """

    @property
    def id(self) -> str:
        """Stable within one recommendation run - what a user accepts or rejects by name."""
        ...

    @property
    def rule(self) -> str:
        """The recommendation rule id that produced this suggestion."""
        ...

    @property
    def summary(self) -> str:
        """One line: what this changes, and why."""
        ...

    @property
    def components(self) -> tuple[str, ...]:
        """The components this concerns."""
        ...

    def apply(self, project: Project) -> Project:
        """Return a new project with this suggestion applied. The receiver is unchanged."""
        ...


@dataclass(frozen=True, slots=True)
class AddConnection:
    """Add one edge between two components that already exist in the project."""

    id: str
    rule: str
    summary: str
    connection: Connection

    @property
    def components(self) -> tuple[str, ...]:
        """The two components the new edge would join."""
        return (self.connection.source, self.connection.target)

    def apply(self, project: Project) -> Project:
        """Return a new project with :attr:`connection` added."""
        return project.with_connection(self.connection)


@dataclass(frozen=True, slots=True)
class UpdateComponentTechnology:
    """Replace one component's technology, keeping every other field unchanged."""

    id: str
    rule: str
    summary: str
    component_id: str
    technology: str

    @property
    def components(self) -> tuple[str, ...]:
        """The single component whose technology would change."""
        return (self.component_id,)

    def apply(self, project: Project) -> Project:
        """Return a new project with :attr:`component_id`'s technology set to :attr:`technology`."""
        current = project.component(self.component_id)
        updated = current.model_copy(update={"technology": self.technology})
        return project.with_updated_component(updated)
