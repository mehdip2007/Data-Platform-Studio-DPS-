"""A directed, role-bearing relationship between two components.

Reading direction is fixed and load-bearing: ``source`` *uses* ``target``. Airflow orchestrating
Spark is ``Connection(source="airflow", target="spark", role=ORCHESTRATES)``. Everything
downstream depends on that convention - startup ordering brings targets up first, diagrams draw
the arrow from user to used, and the documentation generator narrates data flow along it.

Connections reference components by id rather than by object (ADR-0003). That keeps the model a
flat, serializable document with no reference cycles, and means a component can be replaced
without rewriting every edge that touches it.
"""

from __future__ import annotations

from typing import Self

from pydantic import Field, model_validator

from dps.core.errors import SelfConnectionError
from dps.core.model.base import DpsModel
from dps.core.model.enums import ConnectionRole
from dps.core.model.primitives import ComponentId

__all__ = ["Connection"]


class Connection(DpsModel):
    """An edge in the platform's dependency graph."""

    source: ComponentId = Field(description="The component that uses the target.")
    target: ComponentId = Field(description="The component being used.")
    role: ConnectionRole = Field(description="What the source does with the target.")
    description: str = Field(
        default="", description="Optional prose, surfaced in generated data-flow documentation."
    )

    @property
    def key(self) -> tuple[str, str, str]:
        """The natural key of this edge, used to reject duplicates and to diff projects."""
        return (self.source, self.target, self.role.value)

    @model_validator(mode="after")
    def _reject_self_connection(self) -> Self:
        if self.source == self.target:
            raise SelfConnectionError(self.source)
        return self
