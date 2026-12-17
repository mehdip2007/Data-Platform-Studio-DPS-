"""The real runner's decisions, with ``which`` and ``subprocess.run`` replaced: no Docker."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from dps.deployment import ComposeResult, DockerComposeRunner


class _Process:
    """Stands in for ``subprocess.run``: records calls, answers from a script keyed by argv."""

    def __init__(self, answers: dict[tuple[str, ...], Any] | None = None) -> None:
        self.answers = answers or {}
        self.calls: list[tuple[list[str], dict[str, Any]]] = []

    def __call__(self, argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.calls.append((argv, kwargs))
        answer = self.answers.get(tuple(argv), (0, "", ""))
        if isinstance(answer, BaseException):
            raise answer
        code, out, err = answer
        return subprocess.CompletedProcess(argv, code, out, err)


def _runner(process: _Process, *, docker_found: bool = True) -> DockerComposeRunner:
    return DockerComposeRunner(
        which=lambda name: f"/usr/bin/{name}" if docker_found else None,
        run=process,
    )


class TestAvailable:
    def test_usable_when_docker_daemon_and_compose_all_answer(self) -> None:
        process = _Process()
        assert _runner(process).available() is None
        assert [argv for argv, _ in process.calls] == [
            ["docker", "info"],
            ["docker", "compose", "version"],
        ]

    def test_names_a_missing_docker_binary_without_running_anything(self) -> None:
        process = _Process()
        reason = _runner(process, docker_found=False).available()
        assert reason is not None
        assert "not installed" in reason
        assert "dps generate" in reason
        assert process.calls == []

    def test_names_an_unreachable_daemon_with_dockers_first_line(self) -> None:
        process = _Process({("docker", "info"): (1, "", "\nCannot connect to the daemon\nmore")})
        reason = _runner(process).available()
        assert reason == "the Docker daemon is not running or not reachable: " + (
            "Cannot connect to the daemon"
        )

    def test_names_a_missing_compose_plugin_even_without_stderr(self) -> None:
        process = _Process({("docker", "compose", "version"): (1, "", "")})
        assert _runner(process).available() == "the Docker Compose plugin is not installed"

    def test_a_probe_that_times_out_is_unavailable_not_a_crash(self) -> None:
        process = _Process({("docker", "info"): subprocess.TimeoutExpired("docker info", 15)})
        reason = _runner(process).available()
        assert reason is not None
        assert reason.startswith("the Docker daemon is not running")


class TestRun:
    def test_passes_an_argument_list_never_a_shell(self, tmp_path: Path) -> None:
        process = _Process({("docker", "compose", "-p", "shop", "ps"): (0, "NAME\n", "warn\n")})
        result = _runner(process).run(["-p", "shop", "ps"], tmp_path, {"A": "1"})

        assert result == ComposeResult(0, "NAME\n", "warn\n")
        argv, kwargs = process.calls[0]
        assert argv == ["docker", "compose", "-p", "shop", "ps"]
        assert kwargs["cwd"] == tmp_path
        assert kwargs["env"] == {"A": "1"}
        assert kwargs.get("shell", False) is False

    def test_a_failure_is_returned_not_raised(self, tmp_path: Path) -> None:
        process = _Process({("docker", "compose", "up"): (17, "", "boom")})
        result = _runner(process).run(["up"], tmp_path, {})
        assert not result.ok
        assert result.returncode == 17
