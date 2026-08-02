"""Runtime shape of a component: what it needs, what it stores, what it listens on.

These types are technology-agnostic on purpose. "Two cores, four gigabytes, one persistent
volume mounted at /var/lib/data, listening on 5432" is a statement every target - Docker Compose,
Helm values, Terraform - can render, whereas a Compose ``deploy.resources`` block or a Kubernetes
``resources.limits`` block is a statement only one of them can. Generators translate outward from
these types; nothing translates inward.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from dps.core.model.base import DpsModel
from dps.core.model.enums import ExposureKind
from dps.core.model.primitives import Slug

__all__ = ["PortBinding", "ResourceRequest", "Volume"]

MIN_PORT = 1
MAX_PORT = 65535


class ResourceRequest(DpsModel):
    """The compute a component asks for.

    ``None`` means "unspecified", which is a genuinely different statement from "zero": an
    unspecified limit tells the generator to omit the constraint entirely and let the runtime
    decide, which is the right default for local development.
    """

    cpu: float | None = Field(default=None, gt=0, description="CPU cores, fractional allowed.")
    memory_mb: int | None = Field(default=None, gt=0, description="Memory in mebibytes.")
    replicas: int = Field(default=1, ge=1, description="Number of instances to run.")


class Volume(DpsModel):
    """Durable storage attached to a component."""

    name: Slug = Field(description="Unique within the owning component.")
    mount_path: str = Field(
        min_length=1, description="Absolute path the volume is mounted at inside the component."
    )
    size_gb: int | None = Field(
        default=None, gt=0, description="Requested size; unspecified means the target decides."
    )
    persistent: bool = Field(
        default=True,
        description="False marks scratch space that may be discarded between restarts.",
    )


class PortBinding(DpsModel):
    """A network port a component listens on.

    ``host_port`` is optional and separate from ``container_port`` because publishing a port to
    the host is a property of *how the platform is deployed*, not of the component itself. The
    validation engine uses these to detect host port conflicts across components.
    """

    name: Slug = Field(description="Unique within the owning component, e.g. 'sql' or 'metrics'.")
    container_port: int = Field(ge=MIN_PORT, le=MAX_PORT)
    host_port: int | None = Field(default=None, ge=MIN_PORT, le=MAX_PORT)
    protocol: Literal["tcp", "udp"] = "tcp"
    exposure: ExposureKind = ExposureKind.INTERNAL
