"""Tests for GenerationProblem and GenerationReport."""

from __future__ import annotations

import pytest

from dps.generation import GenerationProblem, GenerationReport


class TestGenerationReport:
    def test_defaults_to_empty(self) -> None:
        report = GenerationReport()
        assert report.artifacts == {}
        assert report.problems == ()
        assert report.ok is False

    def test_ok_when_at_least_one_artifact_was_produced(self) -> None:
        report = GenerationReport(artifacts={"docker-compose.yml": "services: {}\n"})
        assert report.ok is True

    def test_problems_carry_the_component_or_none(self) -> None:
        problem = GenerationProblem(component_id="db", message="no template")
        project_level = GenerationProblem(component_id=None, message="nothing generated")
        assert problem.component_id == "db"
        assert project_level.component_id is None

    def test_is_immutable(self) -> None:
        report = GenerationReport()
        with pytest.raises(AttributeError):
            report.artifacts = {}  # type: ignore[misc]
