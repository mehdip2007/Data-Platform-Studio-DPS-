"""Everything a recommendation rule is allowed to look at.

Mirrors :class:`dps.core.ports.component_rules.RuleContext` deliberately: a rule proposing a
change needs the same view of the project a rule *finding* a problem needs, plus the issues found
so far - it is answering "given what is wrong, what would fix it", not re-deriving what is wrong.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from dps.core.ports.technology_catalog import PermissiveTechnologyCatalog

if TYPE_CHECKING:
    from dps.core.issues import Issue
    from dps.core.model.graph import ProjectGraph
    from dps.core.model.project import Project
    from dps.core.ports.technology_catalog import TechnologyCatalog

__all__ = ["RecommendationContext", "context_for"]


@dataclass(frozen=True, slots=True)
class RecommendationContext:
    """What a recommendation rule may look at.

    Attributes:
        project: The project to propose changes to.
        catalog: The technology catalog, for asking what technologies exist in a category.
        issues: What is currently wrong with the project - typically a validation report's
            issues. Rules filter this by rule id via :meth:`issues_for` rather than re-deriving
            what is wrong themselves.
    """

    project: Project
    catalog: TechnologyCatalog
    issues: tuple[Issue, ...] = ()

    @property
    def graph(self) -> ProjectGraph:
        """The project's derived topology - adjacency, startup order, cycles."""
        return self.project.graph

    def issues_for(self, rule: str) -> tuple[Issue, ...]:
        """Every issue produced by one validation rule.

        Args:
            rule: The validation rule id to filter by, e.g. ``deps.streaming-without-consumer``.

        Returns:
            The matching issues, in the order they appear in ``issues``.
        """
        return tuple(issue for issue in self.issues if issue.rule == rule)


def context_for(
    project: Project,
    issues: tuple[Issue, ...] = (),
    catalog: TechnologyCatalog | None = None,
) -> RecommendationContext:
    """Build a :class:`RecommendationContext`, defaulting the catalog to the permissive one.

    Args:
        project: The project to propose changes to.
        issues: What is currently wrong with it.
        catalog: The technology catalog, or ``None`` for one that knows no technologies.

    Returns:
        A context ready to hand to a rule.
    """
    return RecommendationContext(
        project=project, catalog=catalog or PermissiveTechnologyCatalog(), issues=issues
    )
