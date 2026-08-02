"""The seam between the core and the plugin ecosystem.

``Component.settings`` is deliberately opaque to the core (ADR-0003): the core cannot know that a
Postgres component has ``max_connections`` without importing something that knows about Postgres,
which would violate the dependency rule of ADR-0001 and make "add a technology" mean "edit the
core".

The core therefore declares *what it needs* - the ability to ask whether a settings mapping is
acceptable for a technology - as a Protocol, and the plugin registry (M2) supplies it. Dependency
inversion: the abstraction lives with the consumer, the implementation lives with the plugin.

Until M2 lands, :class:`PermissiveSettingsResolver` is the default. It accepts everything, which
is honest about the current state: nothing knows enough to reject anything yet.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol, runtime_checkable

__all__ = [
    "PermissiveSettingsResolver",
    "SettingsIssue",
    "SettingsSchemaResolver",
]

Severity = Literal["error", "warning"]


@dataclass(frozen=True, slots=True)
class SettingsIssue:
    """One problem found in a component's plugin-owned settings.

    Carries a JSON-pointer-ish ``path`` so a UI can highlight the offending field, and a
    ``message`` that explains why the value is wrong rather than merely that it is - the same
    obligation the rest of the system's errors carry.
    """

    path: str
    message: str
    severity: Severity = "error"

    def __str__(self) -> str:
        location = self.path or "<root>"
        return f"[{self.severity}] {location}: {self.message}"


@runtime_checkable
class SettingsSchemaResolver(Protocol):
    """Answers questions about a technology's settings on behalf of its plugin."""

    def schema_for(self, technology: str) -> Mapping[str, Any] | None:
        """Return the JSON Schema describing a technology's settings.

        Args:
            technology: The plugin identifier carried by ``Component.technology``.

        Returns:
            A JSON Schema document, or ``None`` if the technology is unknown or declares no
            settings schema.
        """
        ...

    def validate_settings(
        self, technology: str, settings: Mapping[str, Any]
    ) -> tuple[SettingsIssue, ...]:
        """Check a settings mapping against the owning plugin's rules.

        Args:
            technology: The plugin identifier carried by ``Component.technology``.
            settings: The component's settings, as plain builtins.

        Returns:
            Every issue found. An empty tuple means the settings are acceptable. Implementations
            report all issues rather than stopping at the first, so a user can fix a form in one
            pass instead of one field per round-trip.
        """
        ...


class PermissiveSettingsResolver:
    """A resolver that knows no technologies and rejects nothing.

    The default until the plugin registry exists (M2). It is a real implementation rather than a
    ``None`` check scattered through the core, so that call sites can always depend on the port
    being present.
    """

    def schema_for(self, technology: str) -> Mapping[str, Any] | None:  # noqa: ARG002
        """Return ``None``: this resolver knows no schemas.

        Args:
            technology: Ignored.

        Returns:
            Always ``None``.
        """
        return None

    def validate_settings(
        self,
        technology: str,  # noqa: ARG002
        settings: Mapping[str, Any],  # noqa: ARG002
    ) -> tuple[SettingsIssue, ...]:
        """Return no issues.

        Args:
            technology: Ignored.
            settings: Ignored.

        Returns:
            Always an empty tuple.
        """
        return ()
