"""Secret *references*. Never secret values.

The model has no field anywhere that can hold a credential, and that is a structural guarantee
rather than a convention: a project file is designed to be committed to Git and shared, and the
only reliable way to keep secrets out of one is to give them nowhere to go. Components declare
which secrets they need; the artifact generator renders those declarations into ``.env``
placeholders or into a secret-manager lookup, and the actual value is supplied at deploy time.

See ADR-0003.
"""

from __future__ import annotations

from pydantic import Field

from dps.core.model.base import DpsModel
from dps.core.model.primitives import SecretKey

__all__ = ["SecretRef"]


class SecretRef(DpsModel):
    """A declaration that a component requires a secret, identified by name only."""

    key: SecretKey = Field(
        description="Environment-variable-style name the secret is exposed under, e.g. "
        "'POSTGRES_PASSWORD'. Unique within the owning component."
    )
    description: str = Field(
        default="",
        description="What the secret is for. Surfaced in generated setup documentation.",
    )
    provider_hint: str | None = Field(
        default=None,
        description="Optional hint about where the value should come from, e.g. 'env' or "
        "'vault'. A hint only: the deployment engine decides, and an unknown hint is not "
        "an error.",
    )
    required: bool = Field(
        default=True,
        description="False marks a secret the component can start without.",
    )
