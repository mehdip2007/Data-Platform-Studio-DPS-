"""A single technology in a platform.

:class:`Component` is where the model's central trade-off is resolved (ADR-0003). Its structural
fields - id, category, resources, ports, volumes, secrets - are statically typed and understood
by the core. Its ``settings`` are not: they belong to the plugin that owns ``technology``, and the
core carries them without interpreting them.

That split is what lets a new technology be added by shipping a plugin instead of by editing the
core. The price is that ``settings`` cannot be checked by mypy; it is checked instead at the
plugin boundary, through the port in :mod:`dps.core.ports.settings_schema`.
"""

from __future__ import annotations

from typing import Self

from pydantic import Field, model_validator

from dps.core.errors import DuplicateNameError
from dps.core.model.base import DpsModel
from dps.core.model.enums import StackCategory
from dps.core.model.primitives import (
    ComponentId,
    ImmutableMapping,
    SettingsMapping,
    Slug,
    VersionSpec,
)
from dps.core.model.resources import PortBinding, ResourceRequest, Volume
from dps.core.model.secrets import SecretRef

__all__ = ["Component"]


class Component(DpsModel):
    """One technology playing one role in a platform."""

    id: ComponentId = Field(
        description="Primary key within the project. Stable, human-authored, and used verbatim "
        "as the service name in generated artifacts."
    )
    technology: Slug = Field(
        description="Identifier of the plugin that owns this component, e.g. 'postgres'. The "
        "core never interprets this value; it is resolved by the plugin registry."
    )
    category: StackCategory = Field(description="Which layer of the platform this component is.")
    version: VersionSpec | None = Field(
        default=None,
        description="Technology version. Interpreted by the owning plugin, not by the core.",
    )
    display_name: str = Field(
        default="", description="Human-facing label. Falls back to the id when empty."
    )
    description: str = Field(default="", description="Why this component is in the architecture.")
    settings: SettingsMapping = Field(
        default_factory=ImmutableMapping,
        description="Plugin-owned configuration. Opaque to the core; validated at the plugin "
        "boundary. See dps.core.ports.settings_schema.",
    )
    resources: ResourceRequest = Field(default_factory=ResourceRequest)
    volumes: tuple[Volume, ...] = ()
    ports: tuple[PortBinding, ...] = ()
    secrets: tuple[SecretRef, ...] = ()
    tags: tuple[Slug, ...] = Field(
        default=(), description="Free-form labels for grouping and filtering."
    )

    @property
    def label(self) -> str:
        """The name to show a user: ``display_name`` when set, otherwise the id."""
        return self.display_name or self.id

    @model_validator(mode="after")
    def _check_unique_child_names(self) -> Self:
        """Reject repeated volume names, port names or secret keys within this component.

        Each of these becomes a key in a generated artifact - a Compose volume, a Kubernetes
        container port, an environment variable - so a repeat would silently overwrite rather
        than accumulate.
        """
        _reject_duplicates("volume", [volume.name for volume in self.volumes], self.id)
        _reject_duplicates("port", [port.name for port in self.ports], self.id)
        _reject_duplicates("secret", [secret.key for secret in self.secrets], self.id)
        return self


def _reject_duplicates(kind: str, names: list[str], owner: str) -> None:
    seen: set[str] = set()
    for name in names:
        if name in seen:
            raise DuplicateNameError(kind, name, owner)
        seen.add(name)
