"""Ports: abstractions the core declares and outer layers implement.

Everything here is a Protocol or a trivial default implementation of one. Nothing in this package
may import from ``backend``, ``frontend`` or ``plugins`` - that is the whole point of it existing.
See ADR-0001.
"""

from dps.core.ports.component_rules import (
    ComponentRuleProvider,
    NoComponentRules,
    RuleContext,
    context_for,
)
from dps.core.ports.projects import (
    InMemoryProjectRepository,
    ProjectInfo,
    ProjectRepository,
    ProjectVersionInfo,
)
from dps.core.ports.settings_schema import (
    PermissiveSettingsResolver,
    SettingsSchemaResolver,
)
from dps.core.ports.technology_catalog import (
    DeploymentProfile,
    PermissiveTechnologyCatalog,
    TechnologyCatalog,
    TechnologyProfile,
)
from dps.core.ports.templates import (
    PermissiveTemplateProvider,
    TemplateProvider,
)

__all__ = [
    "ComponentRuleProvider",
    "DeploymentProfile",
    "InMemoryProjectRepository",
    "NoComponentRules",
    "PermissiveSettingsResolver",
    "PermissiveTechnologyCatalog",
    "PermissiveTemplateProvider",
    "ProjectInfo",
    "ProjectRepository",
    "ProjectVersionInfo",
    "RuleContext",
    "SettingsSchemaResolver",
    "TechnologyCatalog",
    "TechnologyProfile",
    "TemplateProvider",
    "context_for",
]
