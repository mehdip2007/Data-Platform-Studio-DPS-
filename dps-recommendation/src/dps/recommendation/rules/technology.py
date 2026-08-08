"""Turn "no plugin provides this technology" into a concrete alternative.

Addresses ``technology.unknown`` (``dps.validation.rules.technology.UnknownTechnology``), whose own
remedy already says to check the spelling and that ``dps plugins list`` shows what is available.
This rule automates exactly that: ask the catalog what is installed in the same category and
propose swapping to it. See ADR-0010 for why this is the one rule allowed to propose a different
technology rather than only a connection - the fix is narrow, an installed alternative in the same
category, rather than a choice among several plausible categories.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.recommendation.suggestion import UpdateComponentTechnology

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.recommendation.context import RecommendationContext
    from dps.recommendation.suggestion import Suggestion

__all__ = ["SuggestKnownTechnology"]


class SuggestKnownTechnology:
    """Propose replacing an unknown technology with an installed one in the same category."""

    id = "recommend.known-technology"
    description = "Propose an installed technology for a component naming an unknown one."
    addresses = "technology.unknown"

    def propose(self, context: RecommendationContext) -> Iterable[Suggestion]:
        """Propose each installed alternative for every component with an unknown technology."""
        for issue in context.issues_for(self.addresses):
            for component_id in issue.components:
                component = context.project.component(component_id)
                for profile in context.catalog.technologies_in(component.category):
                    if profile.technology == component.technology:
                        continue
                    yield UpdateComponentTechnology(
                        id=f"{self.id}:{component.id}:{profile.technology}",
                        rule=self.id,
                        summary=(
                            f"Replace {component.id!r}'s unknown technology "
                            f"{component.technology!r} with {profile.technology!r}, installed "
                            f"and in the same {component.category.value} category."
                        ),
                        component_id=component.id,
                        technology=profile.technology,
                    )
