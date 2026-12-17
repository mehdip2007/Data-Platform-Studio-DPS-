"""A scripted ``ComposeRunner`` and a project that names a secret, shared by the deployment tests.

Nothing in the suite runs Docker (ADR-0021): every test hands the deployer this fake, which records
the arguments it was given and returns what the test scripted.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from dps.deployment import ComposeResult
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import FilesystemSource

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

#: One postgres component that needs a password. Valid against the checked-in plugins.
SHOP = """\
schema_version: 1
name: shop
components:
- id: db
  technology: postgres
  category: storage
  secrets:
  - key: POSTGRES_PASSWORD
    description: superuser password
  - key: PGADMIN_TOKEN
    required: false
"""

#: An unknown technology: a validation error.
BROKEN = """\
schema_version: 1
name: broken
components:
- id: thing
  technology: does-not-exist
  category: storage
"""


#: Absolute, because the CLI tests change directory.
PLUGINS = Path(__file__).resolve().parents[3] / "plugins"


def real_registry() -> Registry:
    """The checked-in plugins only, so the result does not depend on the machine."""
    return Registry(sources=[FilesystemSource([PLUGINS], use_defaults=False)])


@dataclass
class Call:
    """One recorded ``run``."""

    args: tuple[str, ...]
    cwd: Path
    env: dict[str, str]


@dataclass
class FakeRunner:
    """Records every call; ``unavailable`` and ``result`` script the answers."""

    unavailable: str | None = None
    result: ComposeResult = field(default_factory=lambda: ComposeResult(0, "ok\n"))
    calls: list[Call] = field(default_factory=list)
    probes: int = 0

    def available(self) -> str | None:
        self.probes += 1
        return self.unavailable

    def run(self, args: Sequence[str], cwd: Path, env: Mapping[str, str]) -> ComposeResult:
        self.calls.append(Call(tuple(args), cwd, dict(env)))
        return self.result
