"""The seam between the core and what it can know about a technology.

The recommendation and validation engines need to reason about technologies - is this one OLTP or
OLAP, what layer does it sit in - without the core importing a plugin. A full plugin carries
templates, settings schemas, Python modules and docs, none of which the core reads. Putting a
``Plugin`` dataclass in core would drag all of that into the innermost layer and couple core's
release cycle to the manifest format.

The core therefore declares *what it needs* - the ability to ask for a technology's profile - as a
Protocol, and the plugin registry (M2) supplies it. Dependency inversion: the abstraction lives with
the consumer, the implementation lives with the plugin. This mirrors the pattern already established
by :class:`dps.core.ports.settings_schema.SettingsSchemaResolver`. See ADR-0001 and ADR-0006.

Until M2 lands, :class:`PermissiveTechnologyCatalog` is the default. It knows no technologies, which
is honest about the current state: nothing can answer the question yet.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, runtime_checkable

from dps.core.model.enums import StackCategory

__all__ = [
    "DeploymentProfile",
    "PermissiveTechnologyCatalog",
    "TechnologyCatalog",
    "TechnologyProfile",
]


class DeploymentProfile(StrEnum):
    """A coarse hint about how a storage-like technology is meant to be used.

    This is advisory metadata, not a structural property: the recommendation engine consumes it
    heuristically (suggesting Postgres for OLTP, ClickHouse for OLAP) and the core model never
    branches on it. Contrast :class:`~dps.core.model.enums.StackCategory`, which is structural and
    closed - every component has one, and consumers must handle it exhaustively.

    The members here are the known profiles. ADR-0006 makes ``profile`` an *open* enum at the
    manifest boundary: a plugin may declare an unknown slug, the loader warns and treats it as
    no-hint, and ``dps plugins lint`` surfaces the fragmentation. Core's own enum carries the known
    members; openness is a loader concern, not a core one. New members still get an ADR before they
    are added here.
    """

    OLTP = "oltp"
    """Transactional workload - row-oriented, many short queries, strong consistency."""

    OLAP = "olap"
    """Analytical workload - columnar scans over large datasets, aggregation-heavy."""


@dataclass(frozen=True, slots=True)
class TechnologyProfile:
    """The narrow projection of a plugin that the core is allowed to see.

    A plugin carries templates, a settings schema, optional Python rules and documentation; none of
    that belongs in the core. This dataclass carries only what the recommendation and validation
    engines actually need to reason about a technology: which layer it sits in and, where it
    matters, how it is meant to be used.

    Attributes:
        technology: The plugin identifier carried by ``Component.technology``.
        category: The stack layer the technology belongs to.
        profile: An optional deployment hint (e.g. OLTP vs OLAP). ``None`` means the technology
            declares no profile, which is treated exactly like an unknown profile: no hint.
    """

    technology: str
    category: StackCategory
    profile: DeploymentProfile | None = None


@runtime_checkable
class TechnologyCatalog(Protocol):
    """Answers questions about a technology on behalf of its plugin.

    The catalog is to :class:`TechnologyProfile` what
    :class:`~dps.core.ports.settings_schema.SettingsSchemaResolver` is to a settings schema: a seam
    the core declares and the plugin registry (M2) fills. Recommendation and validation depend on
    the port, never on a plugin.
    """

    def profile_for(self, technology: str) -> TechnologyProfile | None:
        """Return the profile of a technology.

        Args:
            technology: The plugin identifier carried by ``Component.technology``.

        Returns:
            The technology's profile, or ``None`` if the technology is unknown or declares none.
        """
        ...

    def technologies_in(self, category: StackCategory) -> tuple[TechnologyProfile, ...]:
        """Return every known technology belonging to a stack category.

        Added for the recommendation engine (M4, ADR-0010): the one question ``profile_for``
        cannot answer is "what could fill this layer", which a recommender needs to turn "no
        plugin provides this technology" into a concrete, installed alternative.

        Args:
            category: The stack layer to look in.

        Returns:
            Matching technologies, in an implementation-defined but stable order.
        """
        ...


class PermissiveTechnologyCatalog:
    """A catalog that knows no technologies and profiles nothing.

    The default until the plugin registry exists (M2). It is a real implementation rather than a
    ``None`` check scattered through the core, so that call sites can always depend on the port
    being present - the same reason ``PermissiveSettingsResolver`` exists.
    """

    def profile_for(self, technology: str) -> TechnologyProfile | None:  # noqa: ARG002
        """Return ``None``: this catalog knows no technologies.

        Args:
            technology: Ignored.

        Returns:
            Always ``None``.
        """
        return None

    def technologies_in(self, category: StackCategory) -> tuple[TechnologyProfile, ...]:  # noqa: ARG002
        """Return no technologies: this catalog knows none.

        Args:
            category: Ignored.

        Returns:
            Always an empty tuple.
        """
        return ()
