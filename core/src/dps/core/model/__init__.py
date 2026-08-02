"""The Canonical Project Model.

Import from this package rather than from the individual modules: the split into modules exists
to keep files small and reviewable, not to expose a layered API. The module layout may change;
these names will not without an ADR.
"""

from dps.core.model.base import DpsModel
from dps.core.model.component import Component
from dps.core.model.connection import Connection
from dps.core.model.enums import ConnectionRole, EnvironmentKind, ExposureKind, StackCategory
from dps.core.model.environment import Environment
from dps.core.model.graph import ProjectGraph
from dps.core.model.primitives import (
    SECRET_KEY_PATTERN,
    SLUG_PATTERN,
    ComponentId,
    ImmutableMapping,
    JsonData,
    JsonValue,
    SecretKey,
    SettingsMapping,
    Slug,
    VersionSpec,
    check_text,
    freeze,
    freeze_mapping,
    thaw,
)
from dps.core.model.project import SCHEMA_VERSION, Project
from dps.core.model.resources import PortBinding, ResourceRequest, Volume
from dps.core.model.secrets import SecretRef

__all__ = [
    "SCHEMA_VERSION",
    "SECRET_KEY_PATTERN",
    "SLUG_PATTERN",
    "Component",
    "ComponentId",
    "Connection",
    "ConnectionRole",
    "DpsModel",
    "Environment",
    "EnvironmentKind",
    "ExposureKind",
    "ImmutableMapping",
    "JsonData",
    "JsonValue",
    "PortBinding",
    "Project",
    "ProjectGraph",
    "ResourceRequest",
    "SecretKey",
    "SecretRef",
    "SettingsMapping",
    "Slug",
    "StackCategory",
    "VersionSpec",
    "Volume",
    "check_text",
    "freeze",
    "freeze_mapping",
    "thaw",
]
