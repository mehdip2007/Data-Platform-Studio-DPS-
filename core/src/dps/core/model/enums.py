"""Closed vocabularies of the Canonical Project Model.

These are the parts of the model that are deliberately *not* extensible by plugins. A plugin
declares which category its technology belongs to and which roles its connections play; it does
not get to invent new categories or roles, because the recommendation engine, the validation
engine and the diagram generator all reason over these vocabularies. An open vocabulary here
would mean each of those subsystems has to handle values it has never seen.

All members are :class:`enum.StrEnum`, so they serialize to plain strings in project files and
read naturally in a diff.
"""

from __future__ import annotations

from enum import StrEnum

__all__ = ["ConnectionRole", "EnvironmentKind", "ExposureKind", "StackCategory"]


class StackCategory(StrEnum):
    """The layer of the data platform a component belongs to.

    This is the charter's list of supported stack categories. It answers "what job does this
    component do", independently of which technology fills the slot - which is precisely what
    lets the recommendation engine suggest a substitute and the validation engine notice a
    missing layer.
    """

    INFRASTRUCTURE = "infrastructure"
    STORAGE = "storage"
    STREAMING = "streaming"
    PROCESSING = "processing"
    TRANSFORMATION = "transformation"
    SCHEDULING = "scheduling"
    WAREHOUSE = "warehouse"
    LAKEHOUSE = "lakehouse"
    VISUALIZATION = "visualization"
    MONITORING = "monitoring"
    OBSERVABILITY = "observability"
    SECURITY = "security"
    MACHINE_LEARNING = "machine-learning"
    DATA_QUALITY = "data-quality"
    """Separately deployed services that assert expectations over data at runtime.

    The honest home for Great Expectations, Soda and equivalents - tools that hold no data of
    their own, do not transform it, and are not infrastructure-health services (``monitoring`` /
    ``observability``). A capability of another component - notably dbt tests - is *not* a
    data-quality component: it stays as settings on the component that owns it. See ADR-0007.
    """


class ConnectionRole(StrEnum):
    """What one component does with another.

    The role is what makes a connection meaningful rather than a bare line on a canvas. The
    validation engine needs it to express rules like "a streaming component with no component
    that ``READS_FROM`` it has no consumers", and the documentation generator needs it to
    describe data flow in prose.
    """

    READS_FROM = "reads-from"
    WRITES_TO = "writes-to"
    QUERIES = "queries"
    ORCHESTRATES = "orchestrates"
    MONITORS = "monitors"
    AUTHENTICATES_WITH = "authenticates-with"
    DEPENDS_ON = "depends-on"


class ExposureKind(StrEnum):
    """How far outside the platform a port is reachable."""

    INTERNAL = "internal"
    """Reachable only by other components on the platform network."""

    CLUSTER = "cluster"
    """Reachable from the surrounding cluster or host, but not from the public internet."""

    PUBLIC = "public"
    """Reachable from outside the deployment boundary."""


class EnvironmentKind(StrEnum):
    """The class of a deployment target.

    Kept coarse on purpose. Generators branch on the *kind* (a local environment may bind host
    ports and use default credentials; a production one must not), while the environment's
    ``name`` stays free-form so teams can have several environments of the same kind.
    """

    LOCAL = "local"
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
