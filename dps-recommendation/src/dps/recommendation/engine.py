"""The engine: run every rule over a project, then verify what they propose.

Deliberately dull, the same way ``dps.validation.engine`` is. The interesting behaviour splits
three ways - rules propose, ``Project.with_*`` applies, ``Validator`` verifies - and the engine's
own job is to run all three in order and make sure nothing it does can go silent: a rule that
raises, a suggestion that cannot be applied, or a suggestion that would introduce a new error each
become a reported outcome rather than a gap in the report (ADR-0010).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.issues import Issue, Severity
from dps.core.ports.technology_catalog import PermissiveTechnologyCatalog
from dps.recommendation.context import RecommendationContext
from dps.recommendation.report import RecommendationReport, RejectedSuggestion
from dps.recommendation.rules import default_rules
from dps.validation import Validator

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from dps.core.model.project import Project
    from dps.core.ports.technology_catalog import TechnologyCatalog
    from dps.recommendation.rule import RecommendationRule
    from dps.recommendation.suggestion import Suggestion

__all__ = ["Recommender"]


class Recommender:
    """Proposes changes to a project, then verifies each one by validating it.

    Every port defaults to its permissive implementation, so the engine works with no plugins
    wired in - it just has less to propose. The CLI passes the real plugin registry and its own
    ``Validator``, so a suggestion is judged by the exact rules the rest of the system holds the
    project to.

    Args:
        rules: The rules to run. When ``None``, the default set is used.
        catalog: Answers which technologies exist in a category.
        validator: Verifies every candidate a suggestion produces. Defaults to a ``Validator``
            using the same catalog.
    """

    def __init__(
        self,
        rules: Sequence[RecommendationRule] | None = None,
        *,
        catalog: TechnologyCatalog | None = None,
        validator: Validator | None = None,
    ) -> None:
        self._catalog = catalog or PermissiveTechnologyCatalog()
        self._validator = validator or Validator(catalog=self._catalog)
        self._rules: tuple[RecommendationRule, ...] = (
            default_rules() if rules is None else tuple(rules)
        )

    @property
    def rules(self) -> tuple[RecommendationRule, ...]:
        """The rules this recommender will run, in registration order."""
        return self._rules

    def recommend(self, project: Project, issues: Iterable[Issue]) -> RecommendationReport:
        """Propose changes that address the given issues, verifying each one.

        Args:
            project: The project to propose changes to.
            issues: What is currently wrong with it - typically ``ValidationReport.issues`` from
                validating the same project.

        Returns:
            A report of what is safe to apply, what was rejected and why, and what went wrong.
            Never raises on account of a rule or a suggestion.
        """
        issues = tuple(issues)
        context = RecommendationContext(project=project, catalog=self._catalog, issues=issues)
        original_errors = frozenset(issue for issue in issues if issue.is_error)

        proposed: list[Suggestion] = []
        failures: list[Issue] = []
        for rule in self._rules:
            try:
                proposed.extend(rule.propose(context))
            except Exception as exc:
                failures.append(_rule_failed(rule, exc))

        accepted: list[Suggestion] = []
        rejected: list[RejectedSuggestion] = []
        for suggestion in proposed:
            outcome = self._verify(suggestion, project, original_errors)
            if isinstance(outcome, RejectedSuggestion):
                rejected.append(outcome)
            elif isinstance(outcome, Issue):
                failures.append(outcome)
            else:
                accepted.append(suggestion)

        return RecommendationReport.of(accepted, rejected=rejected, failures=failures)

    def _verify(
        self,
        suggestion: Suggestion,
        project: Project,
        original_errors: frozenset[Issue],
    ) -> RejectedSuggestion | Issue | None:
        """Apply a suggestion to a candidate project and check it introduced nothing new.

        Returns:
            ``None`` if the suggestion is safe, a ``RejectedSuggestion`` if applying it would
            introduce a new error, or an ``Issue`` describing why ``apply`` itself failed.
        """
        try:
            candidate = suggestion.apply(project)
        except Exception as exc:
            return _suggestion_failed(suggestion, exc)

        candidate_errors = frozenset(self._validator.validate(candidate).errors)
        new_errors = sorted(candidate_errors - original_errors, key=lambda issue: issue.sort_key)
        if new_errors:
            reason = "; ".join(str(issue) for issue in new_errors)
            return RejectedSuggestion(suggestion=suggestion, reason=f"would introduce: {reason}")
        return None


def _rule_failed(rule: RecommendationRule, exc: Exception) -> Issue:
    """Convert a rule that raised into a reportable failure."""
    rule_id = getattr(rule, "id", type(rule).__name__)
    return Issue(
        rule="recommendation.rule-failed",
        message=(
            f"rule {rule_id!r} raised {type(exc).__name__}: {exc}, so whatever it would have "
            f"proposed was not proposed"
        ),
        severity=Severity.ERROR,
        remedy="This is a defect in the rule, not in the project. Please report it.",
    )


def _suggestion_failed(suggestion: Suggestion, exc: Exception) -> Issue:
    """Convert a suggestion whose own ``apply`` raised into a reportable failure."""
    return Issue(
        rule="recommendation.suggestion-failed",
        message=(
            f"suggestion {suggestion.id!r} from rule {suggestion.rule!r} could not be applied: "
            f"{type(exc).__name__}: {exc}"
        ),
        severity=Severity.ERROR,
        remedy="This is a defect in the rule, not in the project. Please report it.",
        components=suggestion.components,
    )
