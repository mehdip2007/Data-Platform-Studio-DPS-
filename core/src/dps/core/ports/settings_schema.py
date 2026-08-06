"""The seam between the core and a technology's own configuration.

``Component.settings`` is deliberately opaque to the core (ADR-0003): the core cannot know that a
Postgres component has ``max_connections`` without importing something that knows about Postgres,
which would violate the dependency rule of ADR-0001 and make "add a technology" mean "edit the
core".

The core therefore declares *what it needs* - the ability to ask whether a settings mapping is
acceptable for a technology - as a Protocol, and the plugin registry supplies it. Dependency
inversion: the abstraction lives with the consumer, the implementation lives with the plugin.

:class:`PermissiveSettingsResolver` is the default for a caller with no registry wired in. It
accepts everything, which is honest: without plugins, nothing knows enough to reject anything.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Protocol, runtime_checkable

from dps.core.issues import Issue

__all__ = [
    "PermissiveSettingsResolver",
    "SettingsSchemaResolver",
]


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

    def validate_settings(self, technology: str, settings: Mapping[str, Any]) -> tuple[Issue, ...]:
        """Check a settings mapping against the owning plugin's rules.

        Args:
            technology: The plugin identifier carried by ``Component.technology``.
            settings: The component's settings, as plain builtins.

        Returns:
            Every issue found. An empty tuple means the settings are acceptable. Implementations
            report all issues rather than stopping at the first, so a user can fix a form in one
            pass instead of one field per round-trip. Issues carry a ``path`` but not a component:
            the resolver is given settings, not a component, so the caller attributes them with
            :meth:`Issue.located`.
        """
        ...


class PermissiveSettingsResolver:
    """A resolver that knows no technologies and rejects nothing.

    The default when no plugin registry is wired in. It is a real implementation rather than a
    ``None`` check scattered through the callers, so a call site can always depend on the port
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
    ) -> tuple[Issue, ...]:
        """Return no issues.

        Args:
            technology: Ignored.
            settings: Ignored.

        Returns:
            Always an empty tuple.
        """
        return ()
