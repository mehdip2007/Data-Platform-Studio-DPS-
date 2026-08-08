"""What a recommendation rule is.

A rule is a small object with a stable id, a one-line description, and a ``propose`` that turns a
:class:`~dps.recommendation.context.RecommendationContext` into suggestions. Mirrors
:class:`dps.validation.rule.Rule` deliberately - the same shape, answering "what would fix this"
instead of "what is wrong".

Rules never raise to report that they found nothing to propose; they *return* no suggestions. An
exception escaping a rule is a bug in the rule, and :class:`~dps.recommendation.engine.Recommender`
treats it as one, the same way the validation engine does.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from dps.recommendation.context import RecommendationContext

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.recommendation.suggestion import Suggestion

__all__ = ["RecommendationContext", "RecommendationRule"]


@runtime_checkable
class RecommendationRule(Protocol):
    """One way of turning a known problem into a proposed fix."""

    @property
    def id(self) -> str:
        """Stable identifier, e.g. ``recommend.connect-streaming-consumer``.

        Appears as every suggestion's ``rule``, so it must not change once released.
        """
        ...

    @property
    def description(self) -> str:
        """One line, present tense, describing what the rule looks for and proposes."""
        ...

    def propose(self, context: RecommendationContext) -> Iterable[Suggestion]:
        """Return every suggestion this rule can make for the current project.

        Args:
            context: The project, what is currently wrong with it, and the technology catalog.

        Returns:
            The suggestions found - an empty iterable when the rule has nothing to propose. A
            suggestion returned here is not yet verified; the engine applies and re-validates it
            before it reaches a report.
        """
        ...
