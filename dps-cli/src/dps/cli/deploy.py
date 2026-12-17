"""``dps deploy``, ``dps status`` and ``dps teardown`` - the only place DPS runs Docker (ADR-0021).

This module builds the three parsers and turns a ``Deployer`` outcome into output and an exit
code. The deciding is done by :mod:`dps.deployment`; loading the project and wiring the registry
and runner stay in :mod:`dps.cli.main`, the composition root.

No secret value is ever printed: a missing secret is reported by key and component only.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from dps.deployment import ComposeOutcome, DeployOutcome, DeployStatus, default_directory

if TYPE_CHECKING:
    import argparse
    from collections.abc import Callable

    from dps.core.model import Project
    from dps.deployment import ComposeResult, Deployer
    from dps.validation import ValidationReport

__all__ = ["DEPLOY_COMMANDS", "add_deploy_parsers", "run_deploy_command"]

DEPLOY_COMMANDS = frozenset({"deploy", "status", "teardown"})


def add_deploy_parsers(
    subparsers: argparse._SubParsersAction[argparse.ArgumentParser],
    common: argparse.ArgumentParser,
    default_project_file: str,
) -> None:
    """Build ``dps deploy``, ``dps status`` and ``dps teardown``."""
    deploy = subparsers.add_parser(
        "deploy",
        parents=[common],
        help="Validate, generate, and run a project with Docker Compose.",
        description=(
            "Validate the project, generate its artifacts into DIR, check every secret it names "
            "has a value, then run `docker compose up -d --remove-orphans`. Re-running after an "
            "edit changes only what changed; volumes are kept."
        ),
    )
    status = subparsers.add_parser(
        "status",
        parents=[common],
        help="Show the project's running containers (docker compose ps).",
    )
    teardown = subparsers.add_parser(
        "teardown",
        parents=[common],
        help="Stop and remove the project's containers (docker compose down).",
    )
    for sub in (deploy, status, teardown):
        sub.add_argument(
            "project",
            nargs="?",
            default=default_project_file,
            help=f"Project file (default: {default_project_file}).",
        )
        sub.add_argument(
            "--dir",
            metavar="DIR",
            default=None,
            help="Deployment directory (default: .dps/deploy/<project-name>).",
        )
    deploy.add_argument(
        "--env-file",
        metavar="FILE",
        default=None,
        help="A dotenv file with secret values, passed to Compose. Never written by DPS.",
    )
    deploy.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate, generate and check secrets, print the command, and stop. No Docker needed.",
    )
    teardown.add_argument(
        "--volumes",
        action="store_true",
        help="Also delete the project's named volumes - its data. Off by default.",
    )


def run_deploy_command(
    args: argparse.Namespace,
    project: Project,
    deployer: Deployer,
    print_report: Callable[[ValidationReport, str], object],
) -> int:
    """Run one of the three commands for an already-loaded project and return the exit code."""
    directory = Path(args.dir) if args.dir else default_directory(project.name)
    env = dict(os.environ)
    if args.command == "status":
        return _finish_compose(deployer.status(project.name, directory=directory, env=env))
    if args.command == "teardown":
        outcome = deployer.teardown(
            project.name, directory=directory, env=env, volumes=args.volumes
        )
        code = _finish_compose(outcome)
        if code == 0:
            kept = "" if args.volumes else " (volumes kept; --volumes deletes them)"
            print(f"tore down {project.name}{kept}")
        return code

    env_file = Path(args.env_file) if args.env_file else None
    if env_file is not None and not env_file.is_file():
        print(f"dps: no env file at {env_file}.", file=sys.stderr)
        return 1
    deployed = deployer.deploy(
        project, directory=directory, env=env, env_file=env_file, dry_run=args.dry_run
    )
    return _finish_deploy(deployed, project.name, print_report)


def _finish_deploy(
    outcome: DeployOutcome,
    project_name: str,
    print_report: Callable[[ValidationReport, str], object],
) -> int:
    """Print what a deploy did and choose its exit code."""
    if outcome.status is DeployStatus.INVALID:
        print("dps: cannot deploy a project with validation errors:", file=sys.stderr)
        print_report(outcome.validation, project_name)
        return 1

    if outcome.generation is not None:
        for problem in outcome.generation.problems:
            where = f"[{problem.component_id}] " if problem.component_id else ""
            print(f"dps: {where}{problem.message}", file=sys.stderr)
    if outcome.status is DeployStatus.NOTHING_GENERATED:
        print("dps: nothing was generated, so there is nothing to deploy.", file=sys.stderr)
        return 1

    for path in outcome.written:
        print(f"wrote {path}")

    if outcome.status is DeployStatus.MISSING_SECRETS:
        count = len(outcome.missing)
        noun = "secret has" if count == 1 else "secrets have"
        print(f"dps: cannot deploy, {count} {noun} no value:", file=sys.stderr)
        for secret in outcome.missing:
            print(f"  {secret.key}  (needed by {secret.component_id})", file=sys.stderr)
        print(
            "dps: export them, or put them in a file and pass --env-file. "
            "The .env.example written above lists every key.",
            file=sys.stderr,
        )
        return 1

    return _finish_compose_run(outcome, project_name)


def _finish_compose_run(outcome: DeployOutcome, project_name: str) -> int:
    """The tail of a deploy that got as far as the Compose step."""
    command = "docker compose " + " ".join(outcome.command)
    if outcome.status is DeployStatus.DRY_RUN:
        print(f"dry run - would run: {command}")
        return 0
    if outcome.status is DeployStatus.DOCKER_UNAVAILABLE:
        print(f"dps: cannot deploy: {_sentence(outcome.unavailable)}", file=sys.stderr)
        return 1

    # DEPLOYED and COMPOSE_FAILED both ran Compose.
    assert outcome.result is not None
    _echo(outcome.result)
    if outcome.status is DeployStatus.COMPOSE_FAILED:
        print(f"dps: `{command}` failed.", file=sys.stderr)
        return outcome.result.returncode
    print(f"deployed {project_name} - see: dps status")
    return 0


def _finish_compose(outcome: ComposeOutcome) -> int:
    """Print what ``status`` or ``teardown`` did and pass Compose's exit code through."""
    if outcome.unavailable is not None:
        print(f"dps: {_sentence(outcome.unavailable)}", file=sys.stderr)
        return 1
    # Set whenever Docker was available.
    assert outcome.result is not None
    _echo(outcome.result)
    return outcome.result.returncode


def _echo(result: ComposeResult) -> None:
    """Pass Compose's own output through, unedited."""
    if result.stdout:
        print(result.stdout, end="" if result.stdout.endswith("\n") else "\n")
    if result.stderr:
        print(result.stderr, end="" if result.stderr.endswith("\n") else "\n", file=sys.stderr)


def _sentence(text: str | None) -> str:
    """``text`` ending in exactly one full stop."""
    return f"{(text or '').rstrip('.')}."
