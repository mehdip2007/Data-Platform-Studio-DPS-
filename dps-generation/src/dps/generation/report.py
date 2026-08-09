"""What the generator produced, and what went wrong producing it.

Mirrors ``dps.validation.report`` and ``dps.recommendation.report`` in shape: an immutable,
inspectable result rather than a side effect, so a caller can render it however it needs to.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = ["GenerationProblem", "GenerationReport"]


@dataclass(frozen=True, slots=True)
class GenerationProblem:
    """One thing that stopped a component, or the whole run, from generating cleanly.

    Attributes:
        component_id: The component this problem is about, or ``None`` for a project-level
            problem - a run where every component was skipped, for instance.
        message: What went wrong and why.
    """

    component_id: str | None
    message: str


@dataclass(frozen=True, slots=True)
class GenerationReport:
    """Everything one generation run produced.

    Attributes:
        artifacts: Relative output path to rendered file content. Empty when nothing generated.
        problems: Every problem encountered, in the order they were found.
    """

    artifacts: Mapping[str, str] = field(default_factory=dict)
    problems: tuple[GenerationProblem, ...] = ()

    @property
    def ok(self) -> bool:
        """Whether at least one artifact was produced."""
        return bool(self.artifacts)
