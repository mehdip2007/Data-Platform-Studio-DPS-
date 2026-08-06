"""The result of validating a project.

A report is a sorted, immutable collection of issues plus the few questions everyone asks of it:
is this valid, what are the errors, what is wrong with this particular component.

Ordering is deterministic - severity, then rule, then components, then field path - so a report can
be diffed between runs and asserted on in a test. The alternative is an order that depends on which
rule happened to run first, which makes every downstream comparison unstable for no reason. Same
discipline the project codec applies to its output.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from dps.core.issues import Severity

if TYPE_CHECKING:
    from collections.abc import Iterable, Mapping

    from dps.core.issues import Issue

__all__ = ["ValidationReport"]


@dataclass(frozen=True, slots=True)
class ValidationReport:
    """Everything validation found, in a stable order.

    Attributes:
        issues: Every issue, sorted. Build one with :meth:`of` rather than passing an unsorted
            tuple here.
    """

    issues: tuple[Issue, ...] = field(default_factory=tuple)

    @classmethod
    def of(cls, issues: Iterable[Issue]) -> ValidationReport:
        """Build a report, sorting the issues into their canonical order.

        Args:
            issues: The issues found, in any order.

        Returns:
            A report whose ``issues`` are sorted deterministically.
        """
        return cls(tuple(sorted(issues, key=lambda issue: issue.sort_key)))

    @property
    def is_valid(self) -> bool:
        """Whether the project is free of errors.

        Warnings and info do not make a project invalid. An architecture mid-design is legitimately
        incomplete, and treating "you have not wired this up yet" as a failure produces an engine
        people route around.
        """
        return not self.errors

    @property
    def errors(self) -> tuple[Issue, ...]:
        """Issues that make generation impossible or wrong."""
        return self.with_severity(Severity.ERROR)

    @property
    def warnings(self) -> tuple[Issue, ...]:
        """Issues that are probably wrong, or incomplete."""
        return self.with_severity(Severity.WARNING)

    @property
    def infos(self) -> tuple[Issue, ...]:
        """Issues worth knowing about that are not defects."""
        return self.with_severity(Severity.INFO)

    def with_severity(self, severity: Severity) -> tuple[Issue, ...]:
        """Every issue at one severity.

        Args:
            severity: The severity to filter by.

        Returns:
            The matching issues, in report order.
        """
        return tuple(issue for issue in self.issues if issue.severity is severity)

    def for_component(self, component_id: str) -> tuple[Issue, ...]:
        """Every issue naming a component.

        Args:
            component_id: The component to filter by.

        Returns:
            The matching issues, in report order.
        """
        return tuple(issue for issue in self.issues if component_id in issue.components)

    def by_component(self) -> Mapping[str, tuple[Issue, ...]]:
        """Group the issues by the components they name.

        An issue naming two components - a port conflict, say - appears under both, because a user
        looking at either one needs to know. Project-level issues appear under the empty string,
        which sorts first and so renders at the top.

        Returns:
            Component id to its issues, in report order, keyed in sorted order.
        """
        grouped: dict[str, list[Issue]] = defaultdict(list)
        for issue in self.issues:
            for component_id in issue.components or ("",):
                grouped[component_id].append(issue)
        return {key: tuple(grouped[key]) for key in sorted(grouped)}

    def rules_triggered(self) -> tuple[str, ...]:
        """The distinct rule ids present, sorted. Useful in tests and for a summary line."""
        return tuple(sorted({issue.rule for issue in self.issues}))

    def __len__(self) -> int:
        return len(self.issues)

    def summary(self) -> str:
        """A one-line count, e.g. ``2 errors, 1 warning``, or ``no problems found``."""
        counts = [
            (len(self.errors), "error"),
            (len(self.warnings), "warning"),
            (len(self.infos), "info"),
        ]
        parts = [
            f"{count} {label}{'' if count == 1 or label == 'info' else 's'}"
            for count, label in counts
            if count
        ]
        return ", ".join(parts) if parts else "no problems found"
