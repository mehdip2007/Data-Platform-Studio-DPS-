"""Which secrets a project needs, and which of them have no value yet.

The project names its secrets (``SecretRef``) and never holds a value (ADR-0003). At deploy time
something has to supply them; this module only checks that something does. Values are looked at to
see whether they are empty and are then forgotten: nothing here stores, returns or prints one
(ADR-0021).

An env file is parsed only to check presence. Compose reads it for real, with its own rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

    from dps.core.model import Project

__all__ = [
    "RequiredSecret",
    "env_example",
    "env_file_keys",
    "missing_secrets",
    "required_secrets",
]


@dataclass(frozen=True)
class RequiredSecret:
    """A secret one component declares.

    Attributes:
        key: The environment-variable name it is exposed under.
        component_id: The component that declares it.
        description: What it is for, from the project.
        required: False when the component can start without it.
    """

    key: str
    component_id: str
    description: str = ""
    required: bool = True


def required_secrets(project: Project) -> tuple[RequiredSecret, ...]:
    """Every secret every component declares, in component then declaration order."""
    return tuple(
        RequiredSecret(secret.key, component.id, secret.description, secret.required)
        for component in project.components
        for secret in component.secrets
    )


def env_file_keys(path: Path) -> frozenset[str]:
    """The keys an env file gives a non-empty value.

    Understands the dotenv subset Compose does for this purpose: blank lines and ``#`` comments are
    skipped, a leading ``export`` is allowed, and surrounding quotes do not count as a value.
    """
    keys: set[str] = set()
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.removeprefix("export ").partition("=")
        if value.strip().strip("\"'"):
            keys.add(key.strip())
    return frozenset(keys)


def missing_secrets(
    secrets: tuple[RequiredSecret, ...],
    env: Mapping[str, str],
    file_keys: frozenset[str] = frozenset(),
) -> tuple[RequiredSecret, ...]:
    """The required secrets with no non-empty value in ``env`` or ``file_keys``.

    Optional secrets are never missing.
    """
    return tuple(
        secret
        for secret in secrets
        if secret.required and not env.get(secret.key) and secret.key not in file_keys
    )


def env_example(secrets: tuple[RequiredSecret, ...]) -> str:
    """A ``.env.example`` naming every secret key, with empty values and what each is for.

    A key two components share is listed once, naming both.
    """
    by_key: dict[str, list[RequiredSecret]] = {}
    for secret in secrets:
        by_key.setdefault(secret.key, []).append(secret)

    lines = [
        "# Secrets this project needs. Copy to .env, fill in the values, and pass it with",
        "# `dps deploy --env-file .env` - or export them in your shell. Never commit the copy.",
    ]
    for key, declared in by_key.items():
        lines.append("")
        users = ", ".join(secret.component_id for secret in declared)
        optional = "" if any(secret.required for secret in declared) else ", optional"
        lines.append(f"# used by: {users}{optional}")
        lines.extend(f"# {secret.description}" for secret in declared if secret.description)
        lines.append(f"{key}=")
    return "\n".join(lines) + "\n"
