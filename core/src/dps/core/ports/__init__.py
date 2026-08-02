"""Ports: abstractions the core declares and outer layers implement.

Everything here is a Protocol or a trivial default implementation of one. Nothing in this package
may import from ``backend``, ``frontend`` or ``plugins`` - that is the whole point of it existing.
See ADR-0001.
"""

from dps.core.ports.settings_schema import (
    PermissiveSettingsResolver,
    SettingsIssue,
    SettingsSchemaResolver,
)

__all__ = ["PermissiveSettingsResolver", "SettingsIssue", "SettingsSchemaResolver"]
