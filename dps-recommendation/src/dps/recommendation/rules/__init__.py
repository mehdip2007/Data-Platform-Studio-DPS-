"""The default recommendation rule set.

One function building the active set, mirroring ``dps.validation.rules.default_rules``: the set is
a value that can be inspected, subset and passed to ``Recommender``, rather than an implicit
registry populated by import side effects.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.recommendation.rules.dependencies import ConnectExistingCounterpart, category_rules
from dps.recommendation.rules.technology import SuggestKnownTechnology

if TYPE_CHECKING:
    from dps.recommendation.rule import RecommendationRule

__all__ = [
    "ConnectExistingCounterpart",
    "SuggestKnownTechnology",
    "category_rules",
    "default_rules",
]


def default_rules() -> tuple[RecommendationRule, ...]:
    """Assemble the recommendation rules DPS runs by default.

    Returns:
        Every built-in rule, in report-friendly order. None of them need a port injected at
        construction time - each reads the catalog it needs from the context it is given.
    """
    return (*category_rules(), SuggestKnownTechnology())
