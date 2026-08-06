"""The vocabulary for "something is wrong with this project".

One type, shared by everything with a problem to report: the settings-schema port, the validation
engine, a plugin's own rules, the CLI, and later the API and the UI. A single vocabulary means a
consumer filters, sorts and renders issues one way regardless of which subsystem produced them.

Issues sit beside :mod:`dps.core.errors` rather than inside it, because they are the other half of
the same obligation. An **error** is raised and stops the work. An **issue** is *data*: a project
can have many at once, and collecting them all is the point - a user should be able to fix a form
in one pass rather than one field per round-trip. A `Project` never contains issues, which is why
this is not part of :mod:`dps.core.model`.

The charter's standard for the validator is that it must explain **why** something is invalid, not
merely that it is. :class:`Issue` is shaped to make that the path of least resistance:

* ``message`` says what is wrong *and* why it matters.
* ``remedy`` says what to do about it, as a separate field rather than more prose - a UI renders it
  differently, and a terse mode drops it.
* ``rule`` is a stable identifier, so an issue can be filtered, counted, linked to documentation
  and eventually suppressed without matching on prose.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum

__all__ = ["Issue", "Severity"]


class Severity(StrEnum):
    """How much a problem matters.

    The distinction that carries weight is ``ERROR`` versus everything else: an error means DPS
    cannot honestly generate a working platform from this project, so it is the line
    ``dps validate`` exits non-zero on.

    An architecture that is mid-design is legitimately incomplete. An engine that reports every
    unfinished edge as an error is one people learn to ignore, so "this looks unfinished" is a
    warning and "worth knowing" is info.
    """

    ERROR = "error"
    """Generation would produce something broken, or is impossible."""

    WARNING = "warning"
    """Probably wrong, or incomplete. Generation will proceed."""

    INFO = "info"
    """Worth knowing. Not a defect."""

    @property
    def rank(self) -> int:
        """Sort order: errors first, then warnings, then info."""
        return _SEVERITY_RANK[self]


_SEVERITY_RANK: dict[Severity, int] = {
    Severity.ERROR: 0,
    Severity.WARNING: 1,
    Severity.INFO: 2,
}


@dataclass(frozen=True, slots=True)
class Issue:
    """One problem found in a project.

    Attributes:
        rule: Stable identifier for the rule that produced this, e.g. ``graph.cycle`` or
            ``settings.schema``. Stable across releases so it can be filtered, counted and
            documented without matching on prose.
        message: What is wrong, and why it is a problem - not merely what was expected.
        severity: How much it matters. Defaults to ``ERROR``, so a rule has to opt *down*: a rule
            author who has not thought about severity should produce the loud answer, not the
            quiet one.
        remedy: What the user should do about it. May be empty.
        components: The components this concerns. Empty for a project-level issue; more than one
            when the problem is a relationship, such as two components claiming the same host port.
        path: Dotted path to the offending field within a component's settings, e.g.
            ``buckets.1``. Empty when the issue is not about a specific field.
    """

    rule: str
    message: str
    severity: Severity = Severity.ERROR
    remedy: str = ""
    components: tuple[str, ...] = ()
    path: str = ""

    @property
    def is_error(self) -> bool:
        """Whether this issue blocks generation."""
        return self.severity is Severity.ERROR

    @property
    def sort_key(self) -> tuple[int, str, tuple[str, ...], str]:
        """Deterministic ordering: severity, then rule, then components, then field path.

        Reports are rendered, diffed and asserted on, so their order must not depend on the order
        the rules happened to run in - the same discipline the project codec applies to its output.
        """
        return (self.severity.rank, self.rule, self.components, self.path)

    def located(self, component_id: str) -> Issue:
        """Return this issue attributed to a component.

        Used where an issue is produced by something that does not know which component it was
        checking - a JSON Schema validating a settings mapping, or a plugin rule reporting a field.

        Args:
            component_id: The component to attribute the issue to.

        Returns:
            The same issue if it already names that component, otherwise a copy with the id
            prepended to ``components``.
        """
        if component_id in self.components:
            return self
        return replace(self, components=(component_id, *self.components))

    def __str__(self) -> str:
        """A one-line summary. Deliberately omits ``remedy``.

        Running the remedy onto the end produces an unreadable run-on sentence, and the field
        exists precisely so a consumer can render it separately - on its own line in the CLI, in
        its own element in a UI.
        """
        where = ".".join(filter(None, (" ".join(self.components), self.path)))
        location = f" {where}:" if where else ""
        return f"[{self.severity}] {self.rule}{location} {self.message}"
