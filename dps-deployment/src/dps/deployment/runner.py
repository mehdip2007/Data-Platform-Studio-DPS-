"""How the deployer reaches Docker: a port, and the one implementation that runs ``docker compose``.

The port exists so the test suite never needs Docker (ADR-0021). The real runner calls the
``docker compose`` command line with an argument list - never a shell string, so nothing in a
project name or a path is ever interpreted by a shell - and hands back what Compose said.

Docker is reached through its CLI rather than the Docker SDK for Python because the SDK does not
implement Compose, and the generated file is written for the ``docker compose`` plugin users
already have.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

__all__ = ["ComposeResult", "ComposeRunner", "DockerComposeRunner"]

#: How long the availability probes may take. ``docker info`` against a daemon that is starting can
#: hang; a deploy that hangs before saying why is worse than one that says "not reachable".
_PROBE_TIMEOUT_SECONDS = 15


@dataclass(frozen=True)
class ComposeResult:
    """What one ``docker compose`` invocation returned.

    Attributes:
        returncode: Compose's exit code.
        stdout: Its standard output, unedited.
        stderr: Its standard error, unedited.
    """

    returncode: int
    stdout: str = ""
    stderr: str = ""

    @property
    def ok(self) -> bool:
        """Whether Compose exited zero."""
        return self.returncode == 0


class ComposeRunner(Protocol):
    """Runs ``docker compose`` with the given arguments."""

    def available(self) -> str | None:
        """Return ``None`` if Compose can be run here, or a sentence saying why it cannot."""
        ...

    def run(self, args: Sequence[str], cwd: Path, env: Mapping[str, str]) -> ComposeResult:
        """Run ``docker compose *args`` in ``cwd`` with ``env`` and return what it said."""
        ...


class DockerComposeRunner:
    """The real runner: the ``docker compose`` command line, through ``subprocess``.

    Args:
        docker: The Docker executable name or path.
        which: Locates an executable on ``PATH``. Injected so availability is testable.
        run: Runs a process. Injected so argument construction is testable without Docker.
    """

    def __init__(
        self,
        docker: str = "docker",
        *,
        which: Callable[[str], str | None] = shutil.which,
        run: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
    ) -> None:
        self._docker = docker
        self._which = which
        self._run = run

    def available(self) -> str | None:
        """Check, in order, that ``docker`` exists, its daemon answers, and Compose is installed."""
        if self._which(self._docker) is None:
            return (
                "the `docker` command is not installed or not on PATH. Install Docker "
                "(https://docs.docker.com/get-docker/); `dps generate` works without it."
            )
        probes = (
            (["info"], "the Docker daemon is not running or not reachable"),
            (["compose", "version"], "the Docker Compose plugin is not installed"),
        )
        for args, problem in probes:
            try:
                completed = self._run(
                    [self._docker, *args],
                    capture_output=True,
                    text=True,
                    timeout=_PROBE_TIMEOUT_SECONDS,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                return f"{problem}: {exc}"
            if completed.returncode != 0:
                detail = _first_line(completed.stderr)
                return f"{problem}: {detail}" if detail else problem
        return None

    def run(self, args: Sequence[str], cwd: Path, env: Mapping[str, str]) -> ComposeResult:
        """Run ``docker compose *args`` and capture its output."""
        completed = self._run(
            [self._docker, "compose", *args],
            cwd=cwd,
            env=dict(env),
            capture_output=True,
            text=True,
            check=False,
        )
        return ComposeResult(completed.returncode, completed.stdout, completed.stderr)


def _first_line(text: str | None) -> str:
    """The first non-blank line of ``text``, stripped, or ``""``."""
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""
