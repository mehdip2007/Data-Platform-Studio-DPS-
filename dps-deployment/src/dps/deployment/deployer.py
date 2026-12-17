"""The deployer: validate, generate, write, check secrets, then run Compose (ADR-0021).

Each step can refuse, and a refusal is an outcome, not an exception: the caller (the CLI) decides
how to tell the user. Steps run in a fixed order and stop at the first refusal, so a deploy never
reaches Docker with a project that is invalid, generated nothing, or is missing a secret.

Files are written before the secrets check on purpose: a deploy refused for a missing secret still
leaves the ``.env.example`` that says what to fill in.

``status`` and ``teardown`` do not validate. They act on what is running, which may have been
deployed from an older version of the file.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from dps.deployment.secrets import (
    RequiredSecret,
    env_example,
    env_file_keys,
    missing_secrets,
    required_secrets,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

    from dps.core.model import Project
    from dps.deployment.runner import ComposeResult, ComposeRunner
    from dps.generation import GenerationReport, Generator
    from dps.validation import ValidationReport, Validator

__all__ = [
    "COMPOSE_FILE",
    "ENV_EXAMPLE_FILE",
    "ComposeOutcome",
    "DeployOutcome",
    "DeployStatus",
    "Deployer",
    "default_directory",
]

COMPOSE_FILE = "docker-compose.yml"
ENV_EXAMPLE_FILE = ".env.example"


def default_directory(project_name: str, base: Path | None = None) -> Path:
    """Where a project is deployed from unless told otherwise: ``.dps/deploy/<name>``."""
    return (base if base is not None else Path.cwd()) / ".dps" / "deploy" / project_name


class DeployStatus(enum.StrEnum):
    """How a deploy ended."""

    DEPLOYED = "deployed"
    DRY_RUN = "dry_run"
    INVALID = "invalid"
    NOTHING_GENERATED = "nothing_generated"
    MISSING_SECRETS = "missing_secrets"
    DOCKER_UNAVAILABLE = "docker_unavailable"
    COMPOSE_FAILED = "compose_failed"


@dataclass(frozen=True)
class DeployOutcome:
    """Everything one deploy did, up to where it stopped.

    Attributes:
        status: How it ended.
        validation: The validation report. Always present.
        generation: The generation report, once generation ran.
        written: The files written, once they were.
        missing: Secrets with no value, for ``MISSING_SECRETS``.
        command: The ``docker compose`` arguments run, or that would have run on a dry run.
        unavailable: Why Docker cannot be used, for ``DOCKER_UNAVAILABLE``.
        result: What Compose said, once it ran.
    """

    status: DeployStatus
    validation: ValidationReport
    generation: GenerationReport | None = None
    written: tuple[Path, ...] = ()
    missing: tuple[RequiredSecret, ...] = ()
    command: tuple[str, ...] = ()
    unavailable: str | None = None
    result: ComposeResult | None = None


@dataclass(frozen=True)
class ComposeOutcome:
    """What ``status`` or ``teardown`` did.

    Attributes:
        command: The ``docker compose`` arguments.
        unavailable: Why Docker cannot be used; when set, nothing ran.
        result: What Compose said, when it ran.
    """

    command: tuple[str, ...]
    unavailable: str | None = None
    result: ComposeResult | None = None


class Deployer:
    """Takes a project to running containers, refusing at the first step that cannot succeed.

    Args:
        validator: The validator whose errors refuse a deploy - the same gate as ``dps generate``.
        generator: Renders the artifacts that are deployed.
        runner: Runs ``docker compose``.
    """

    def __init__(
        self, *, validator: Validator, generator: Generator, runner: ComposeRunner
    ) -> None:
        self._validator = validator
        self._generator = generator
        self._runner = runner

    def deploy(
        self,
        project: Project,
        *,
        directory: Path,
        env: Mapping[str, str],
        env_file: Path | None = None,
        dry_run: bool = False,
    ) -> DeployOutcome:
        """Validate, generate into ``directory``, check secrets, and ``compose up``.

        Args:
            project: What to deploy.
            directory: Where the generated files are written and Compose runs.
            env: The environment Compose runs with; secrets may come from here.
            env_file: A dotenv file Compose reads with ``--env-file``; secrets may come from here.
            dry_run: Stop before running Compose, reporting the command instead.
        """
        validation = self._validator.validate(project)
        if validation.errors:
            return DeployOutcome(DeployStatus.INVALID, validation)

        generation = self._generator.generate(project)
        if not generation.artifacts:
            return DeployOutcome(DeployStatus.NOTHING_GENERATED, validation, generation)

        secrets = required_secrets(project)
        written = _write(directory, generation, secrets)
        file_keys = env_file_keys(env_file) if env_file is not None else frozenset()
        command = (
            *self._base_args(project.name, directory, env_file),
            "up",
            "-d",
            "--remove-orphans",
        )

        missing = missing_secrets(secrets, env, file_keys)
        if missing:
            return DeployOutcome(
                DeployStatus.MISSING_SECRETS,
                validation,
                generation,
                written,
                missing=missing,
                command=command,
            )
        if dry_run:
            return DeployOutcome(
                DeployStatus.DRY_RUN, validation, generation, written, command=command
            )

        unavailable = self._runner.available()
        if unavailable is not None:
            return DeployOutcome(
                DeployStatus.DOCKER_UNAVAILABLE,
                validation,
                generation,
                written,
                command=command,
                unavailable=unavailable,
            )

        result = self._runner.run(command, directory, env)
        status = DeployStatus.DEPLOYED if result.ok else DeployStatus.COMPOSE_FAILED
        return DeployOutcome(
            status, validation, generation, written, command=command, result=result
        )

    def status(
        self, project_name: str, *, directory: Path, env: Mapping[str, str]
    ) -> ComposeOutcome:
        """``docker compose ps`` for the project."""
        return self._compose(project_name, directory, env, ("ps",))

    def teardown(
        self,
        project_name: str,
        *,
        directory: Path,
        env: Mapping[str, str],
        volumes: bool = False,
    ) -> ComposeOutcome:
        """``docker compose down``; with ``volumes``, its named volumes - its data - too."""
        action = ("down", "--remove-orphans", *(("--volumes",) if volumes else ()))
        return self._compose(project_name, directory, env, action)

    def _compose(
        self,
        project_name: str,
        directory: Path,
        env: Mapping[str, str],
        action: tuple[str, ...],
    ) -> ComposeOutcome:
        command = (*self._base_args(project_name, directory, None), *action)
        unavailable = self._runner.available()
        if unavailable is not None:
            return ComposeOutcome(command, unavailable=unavailable)
        # The project name alone finds the containers, so a missing directory is not an error:
        # the files may have been deleted while the platform kept running.
        cwd = directory if directory.is_dir() else Path.cwd()
        return ComposeOutcome(command, result=self._runner.run(command, cwd, env))

    @staticmethod
    def _base_args(project_name: str, directory: Path, env_file: Path | None) -> tuple[str, ...]:
        """``-p NAME [-f FILE] [--env-file FILE]`` - the arguments every command shares."""
        args: list[str] = ["-p", project_name]
        compose_file = directory / COMPOSE_FILE
        if compose_file.is_file():
            args += ["-f", str(compose_file.resolve())]
        if env_file is not None:
            args += ["--env-file", str(env_file.resolve())]
        return tuple(args)


def _write(
    directory: Path,
    generation: GenerationReport,
    secrets: tuple[RequiredSecret, ...],
) -> tuple[Path, ...]:
    """Write every artifact, and the ``.env.example`` when the project names any secret."""
    directory.mkdir(parents=True, exist_ok=True)
    contents = dict(generation.artifacts)
    if secrets:
        contents[ENV_EXAMPLE_FILE] = env_example(secrets)
    written: list[Path] = []
    for rel_path, content in contents.items():
        destination = directory / rel_path
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        written.append(destination)
    return tuple(written)
