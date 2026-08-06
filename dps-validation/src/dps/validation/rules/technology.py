"""Rules about the technology a component names.

``Component.technology`` is a plugin id the core never interprets (ADR-0003). That freedom has a
cost: nothing checks the string until something tries to use it. These rules are that check,
asking the technology catalog rather than knowing anything about technologies themselves.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.issues import Issue, Severity

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.core.ports.component_rules import RuleContext

__all__ = ["CategoryMismatch", "UnknownTechnology"]


class UnknownTechnology:
    """Every component's technology must be provided by some plugin."""

    id = "technology.unknown"
    description = "Every component's technology must resolve to an installed plugin."

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Report each component whose technology no plugin provides."""
        for component in context.project.components:
            if context.catalog.profile_for(component.technology) is None:
                yield Issue(
                    rule=self.id,
                    message=(
                        f"no plugin provides technology {component.technology!r}, so DPS knows "
                        f"nothing about how to configure, validate or generate {component.id!r}"
                    ),
                    severity=Severity.ERROR,
                    remedy=(
                        f"Install the {component.technology!r} plugin, add it to a directory on "
                        f"the plugin search path, or check the spelling. `dps plugins list` shows "
                        f"what is available."
                    ),
                    components=(component.id,),
                )


class CategoryMismatch:
    """A component's declared category should match what its plugin says the technology is."""

    id = "technology.category-mismatch"
    description = "A component's category should agree with its plugin's."

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Report each component filed under a different layer than its plugin declares."""
        for component in context.project.components:
            profile = context.catalog.profile_for(component.technology)
            if profile is None or profile.category is component.category:
                continue
            yield Issue(
                rule=self.id,
                message=(
                    f"{component.id!r} is filed under {component.category}, but the "
                    f"{component.technology!r} plugin describes that technology as "
                    f"{profile.category}. Category-level rules and recommendations will treat it "
                    f"as {component.category}, which is probably not what was meant"
                ),
                severity=Severity.WARNING,
                remedy=(
                    f"Change the component's category to {profile.category}, or use a technology "
                    f"that belongs in {component.category}."
                ),
                components=(component.id,),
            )
