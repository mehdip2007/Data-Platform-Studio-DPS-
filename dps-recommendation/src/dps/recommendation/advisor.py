"""The seam an AI architectural advisor will sit behind.

ROADMAP.md's M4 scope: "The AI layer behind a port, so the deterministic engine works without it."
Nothing implements this port yet, and :class:`~dps.recommendation.engine.Recommender` does not call
one - M4 is the deterministic layer only. The port exists now so the dependency direction is fixed
before M10 needs it: an advisor proposes, exactly as a ``RecommendationRule`` does, and its output
would go through the same apply-and-revalidate gate every other suggestion goes through
(ADR-0010). The AI never edits deployment files or the model directly - it can only ever hand back
a :class:`~dps.recommendation.suggestion.Suggestion` for the deterministic layer to verify, the
same as any other proposer.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.recommendation.context import RecommendationContext
    from dps.recommendation.suggestion import Suggestion

__all__ = ["Advisor"]


@runtime_checkable
class Advisor(Protocol):
    """A source of suggestions that reasons about the project rather than matching a fixed rule.

    Structurally identical to :class:`~dps.recommendation.rule.RecommendationRule`'s ``propose`` on
    purpose: from the engine's point of view, an AI advisor is just another proposer whose output
    gets the same scrutiny, not a privileged second pipeline.
    """

    def advise(self, context: RecommendationContext) -> Iterable[Suggestion]:
        """Propose changes an AI judged useful for the current project.

        Args:
            context: The project, what is currently wrong with it, and the technology catalog.

        Returns:
            Suggestions to be applied and re-validated exactly like any rule's output. Never
            raises on account of the model backing it - a failure here is reported the same way a
            rule's failure is.
        """
        ...
