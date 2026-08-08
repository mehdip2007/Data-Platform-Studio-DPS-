"""Tests for the Generator engine and the report it produces."""

from __future__ import annotations

import yaml
from tests.unit.generation.builders import FakeTemplateProvider, component, edge, project_of

from dps.core.model import Volume
from dps.generation import Generator


class TestSkippingUntemplatedComponents:
    def test_a_component_with_no_template_is_skipped_and_reported(self) -> None:
        project = project_of([component("db", technology="mystery")])
        report = Generator(templates=FakeTemplateProvider()).generate(project)
        assert report.artifacts == {}
        assert len(report.problems) == 2
        problem = next(p for p in report.problems if p.component_id == "db")
        assert "mystery" in problem.message

    def test_one_untemplated_component_does_not_block_the_rest(self) -> None:
        project = project_of(
            [component("db", technology="mystery"), component("app", technology="known")]
        )
        templates = FakeTemplateProvider().with_template("known", "docker-compose", "image: app\n")
        report = Generator(templates=templates).generate(project)
        assert report.ok is True
        document = yaml.safe_load(report.artifacts["docker-compose.yml"])
        assert "app" in document["services"]
        assert "db" not in document["services"]
        assert len(report.problems) == 1


class TestRenderFailureIsolation:
    def test_a_broken_template_is_skipped_and_reported_not_raised(self) -> None:
        project = project_of([component("db", technology="broken")])
        templates = FakeTemplateProvider().with_template(
            "broken", "docker-compose", "image: {{ unclosed\n"
        )
        report = Generator(templates=templates).generate(project)
        assert report.artifacts == {}
        assert len(report.problems) == 2
        assert any(p.component_id == "db" for p in report.problems)


class TestComposition:
    def test_a_healthy_project_generates_one_service_per_component(self) -> None:
        project = project_of(
            [component("db", technology="postgres"), component("app", technology="worker")],
            [edge("app", "db")],
        )
        templates = (
            FakeTemplateProvider()
            .with_template("postgres", "docker-compose", "image: postgres:16\n")
            .with_template("worker", "docker-compose", "image: worker:1\n")
        )
        report = Generator(templates=templates).generate(project)
        document = yaml.safe_load(report.artifacts["docker-compose.yml"])
        assert set(document["services"]) == {"db", "app"}
        assert document["services"]["app"]["depends_on"] == ["db"]
        assert report.problems == ()

    def test_a_dangling_depends_on_to_a_skipped_component_is_dropped(self) -> None:
        project = project_of(
            [component("db", technology="mystery"), component("app", technology="worker")],
            [edge("app", "db")],
        )
        templates = FakeTemplateProvider().with_template(
            "worker", "docker-compose", "image: worker:1\n"
        )
        report = Generator(templates=templates).generate(project)
        document = yaml.safe_load(report.artifacts["docker-compose.yml"])
        assert "depends_on" not in document["services"]["app"]

    def test_named_volumes_are_collected_at_the_top_level(self) -> None:
        project = project_of(
            [
                component(
                    "db",
                    technology="postgres",
                    volumes=(Volume(name="pgdata", mount_path="/data"),),
                )
            ]
        )
        templates = FakeTemplateProvider().with_template(
            "postgres", "docker-compose", "image: postgres:16\n"
        )
        report = Generator(templates=templates).generate(project)
        document = yaml.safe_load(report.artifacts["docker-compose.yml"])
        assert document["volumes"] == {"db-pgdata": {}}


class TestTotalFailure:
    def test_when_every_component_is_skipped_no_artifact_is_produced(self) -> None:
        project = project_of([component("db", technology="mystery")])
        report = Generator(templates=FakeTemplateProvider()).generate(project)
        assert report.artifacts == {}
        assert report.ok is False
        assert any(p.component_id is None for p in report.problems)

    def test_an_empty_project_produces_no_artifact_and_a_project_level_problem(self) -> None:
        report = Generator(templates=FakeTemplateProvider()).generate(project_of())
        assert report.artifacts == {}
        assert report.ok is False


class TestDefaults:
    def test_works_with_no_template_provider_wired_in(self) -> None:
        """Permissive provider by default, so it runs - it just skips everything."""
        report = Generator().generate(project_of([component("db")]))
        assert report.artifacts == {}
        assert (
            len(report.problems) == 2
        )  # the component, then the project-level "nothing generated"
