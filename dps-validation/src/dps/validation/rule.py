"""What a rule is.

A rule is a small object with a stable id, a one-line description, and a ``check`` that turns a
:class:`~dps.core.ports.component_rules.RuleContext` into issues. Small enough that each lives in a
module with its siblings and is testable on its own - the charter's "no god classes" applied to the
place it is most tempting to write one.

Rules never raise to report a problem; they *return* issues. An exception escaping a rule is a bug
in the rule, and the engine treats it as one.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

from dps.core.ports.component_rules import RuleContext

if TYPE_CHECKING:
    from collections.abc import Iterable

    from dps.core.issues import Issue

__all__ = ["Rule", "RuleContext"]


@runtime_checkable
class Rule(Protocol):
    """One thing that can be wrong with an architecture.

    Note that ``runtime_checkable`` only verifies that the members exist, not their types. mypy
    does the real checking; the runtime check is a coarse guard. Both ``id`` and ``description``
    are required regardless - the engine reads the first when a rule crashes, and the CLI reads
    the second when listing what it checks.
    """

    @property
    def id(self) -> str:
        """Stable identifier, e.g. ``graph.cycle``.

        Appears in every issue the rule produces, so it must not change once released: it is what
        a user filters on and what documentation links to.

        Declared read-only rather than as a plain attribute so that a frozen dataclass can be a
        rule - `MissingCounterpart` is one, and a mutable protocol attribute would exclude it.
        """
        ...

    @property
    def description(self) -> str:
        """One line, present tense, describing what the rule looks for."""
        ...

    def check(self, context: RuleContext) -> Iterable[Issue]:
        """Return every issue this rule finds in the project.

        Args:
            context: The project, its derived graph, and the technology catalog.

        Returns:
            The issues found - an empty iterable when the rule is satisfied. Rules yield every
            instance rather than stopping at the first, so a user sees the whole picture.
        """
        ...
