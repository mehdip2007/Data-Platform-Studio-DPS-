"""Data Platform Studio core.

The innermost layer of the architecture. It owns the Canonical Project Model and the ports that
outer layers implement, and it depends on nothing else inside DPS - not the backend, not the
frontend, not any plugin. See ADR-0001 and ADR-0003.
"""

from dps.core.issues import Issue, Severity
from dps.core.model import (
    SCHEMA_VERSION,
    Component,
    Connection,
    ConnectionRole,
    Environment,
    EnvironmentKind,
    ExposureKind,
    PortBinding,
    Project,
    ProjectGraph,
    ResourceRequest,
    SecretRef,
    StackCategory,
    Volume,
)

__version__ = "0.2.0"

__all__ = [
    "SCHEMA_VERSION",
    "Component",
    "Connection",
    "ConnectionRole",
    "Environment",
    "EnvironmentKind",
    "ExposureKind",
    "Issue",
    "PortBinding",
    "Project",
    "ProjectGraph",
    "ResourceRequest",
    "SecretRef",
    "Severity",
    "StackCategory",
    "Volume",
    "__version__",
]
