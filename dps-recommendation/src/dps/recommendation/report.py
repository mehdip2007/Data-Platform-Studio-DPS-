"""What one recommendation run produced: suggestions, what was held back, and what broke.

ADR-0010 decides that the engine validates every suggestion it makes by actually validating the
candidate project applying it would produce. A suggestion that would introduce a new error is
never offered - it is *rejected*, and the rejection stays visible with its reason rather than
disappearing, the same "never silent" standard the rest of the charter is held to.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.core.issues import Issue
    from dps.recommendation.suggestion import Suggestion

__all__ = ["RecommendationReport", "RejectedSuggestion"]


@dataclass(frozen=True, slots=True)
class RejectedSuggestion:
    """A suggestion that was proposed and then held back.

    Attributes:
        suggestion: What was proposed.
        reason: Why it was not offered - the new error(s) applying it would have introduced.
    """

    suggestion: Suggestion
    reason: str


@dataclass(frozen=True, slots=True)
class RecommendationReport:
    """Everything one recommendation run produced, in a stable order.

    Attributes:
        suggestions: Verified safe to apply - accepting one introduces no new validation error.
        rejected: Proposed, then held back because applying it would have made the project worse.
        failures: A rule that raised, or a suggestion whose own ``apply`` raised. Reported rather
            than dropped, the same posture the validation engine takes toward a rule that raises.
    """

    suggestions: tuple[Suggestion, ...] = ()
    rejected: tuple[RejectedSuggestion, ...] = ()
    failures: tuple[Issue, ...] = ()

    @classmethod
    def of(
        cls,
        suggestions: Iterable[Suggestion],
        *,
        rejected: Iterable[RejectedSuggestion] = (),
        failures: Iterable[Issue] = (),
    ) -> RecommendationReport:
        """Build a report, sorting suggestions and rejections into a stable order.

        Args:
            suggestions: The suggestions verified safe to apply.
            rejected: The suggestions held back, with why.
            failures: What went wrong while producing or verifying suggestions.

        Returns:
            A report whose ``suggestions``, ``rejected`` and ``failures`` are each sorted
            deterministically, so a report can be diffed between runs and asserted on in a test.
        """
        return cls(
            suggestions=tuple(sorted(suggestions, key=lambda s: (s.rule, s.id))),
            rejected=tuple(sorted(rejected, key=lambda r: (r.suggestion.rule, r.suggestion.id))),
            failures=tuple(sorted(failures, key=lambda issue: issue.sort_key)),
        )

    def by_id(self, suggestion_id: str) -> Suggestion | None:
        """Look up an accepted suggestion by id.

        Args:
            suggestion_id: The suggestion's ``id``.

        Returns:
            The matching suggestion, or ``None`` if no accepted suggestion has that id.
        """
        for suggestion in self.suggestions:
            if suggestion.id == suggestion_id:
                return suggestion
        return None

    def __len__(self) -> int:
        return len(self.suggestions)

    def summary(self) -> str:
        """A one-line count, e.g. ``2 suggestions, 1 rejected``, or ``no suggestions``."""
        counts = [
            (len(self.suggestions), "suggestion"),
            (len(self.rejected), "rejected"),
            (len(self.failures), "failed"),
        ]
        parts = [
            f"{count} {label}{'s' if count != 1 and label == 'suggestion' else ''}"
            for count, label in counts
            if count
        ]
        return ", ".join(parts) if parts else "no suggestions"
