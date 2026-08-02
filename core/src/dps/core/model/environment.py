"""A deployment target for a project.

An environment says *where* a platform runs and what varies about it, not *what* the platform is.
The component set is a property of the project and is the same in every environment; if two
environments need different components they are different architectures and should be different
projects.

Deliberately minimal in this milestone: an environment carries a kind and variables, and nothing
else. Per-component overrides are the obvious next feature and are deliberately absent, because
override *merge semantics* - shallow or deep, whether a plugin can veto an override, how a
diff is displayed - is an architectural decision that deserves its own ADR rather than an
improvised implementation. See docs/project-model/future-work.md.
"""

from __future__ import annotations

from pydantic import Field

from dps.core.model.base import DpsModel
from dps.core.model.enums import EnvironmentKind
from dps.core.model.primitives import ImmutableMapping, SettingsMapping, Slug

__all__ = ["Environment"]


class Environment(DpsModel):
    """One place the platform is deployed to."""

    name: Slug = Field(description="Unique within the project, e.g. 'local' or 'eu-prod'.")
    kind: EnvironmentKind = Field(
        description="The class of target. Generators branch on this: a local environment may "
        "bind host ports and use development defaults, a production one may not."
    )
    description: str = Field(default="")
    variables: SettingsMapping = Field(
        default_factory=ImmutableMapping,
        description="Non-secret environment configuration. Secrets are declared as SecretRef on "
        "the components that need them and never appear here.",
    )
