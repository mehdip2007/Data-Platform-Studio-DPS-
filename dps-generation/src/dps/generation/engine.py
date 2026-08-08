"""The Docker Compose generator: renders one service per component, then assembles the file.

Deliberately dull, the same way ``dps.validation.engine`` and ``dps.recommendation.engine`` are.
Three things can go wrong rendering one component - no template, a template that will not render,
output that is not YAML - and each becomes a ``GenerationProblem`` rather than an exception, so
one broken plugin does not stop the rest of the project from generating (mirrors the
rule-failure isolation in ``dps.recommendation.engine``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import yaml

from dps.core.ports.templates import PermissiveTemplateProvider
from dps.generation.compose import merge_structural_fields, named_volumes
from dps.generation.rendering import RenderError, render_fragment
from dps.generation.report import GenerationProblem, GenerationReport

if TYPE_CHECKING:
    from dps.core.model.component import Component
    from dps.core.model.project import Project
    from dps.core.ports.templates import TemplateProvider

__all__ = ["Generator"]

#: The only target this milestone renders. See ADR-0011 for why Helm is a later, additive target.
DOCKER_COMPOSE_TARGET = "docker-compose"


class Generator:
    """Renders a project's Docker Compose file.

    Args:
        templates: Answers which template a technology declares. Defaults to a provider that
            knows none, so the engine works with no plugins wired in - it just skips every
            component and reports why.
    """

    def __init__(self, templates: TemplateProvider | None = None) -> None:
        self._templates = templates or PermissiveTemplateProvider()

    def generate(self, project: Project) -> GenerationReport:
        """Render every component and assemble one ``docker-compose.yml``.

        Args:
            project: The project to generate from. Not validated here - the caller decides
                whether validation errors should block generation (the CLI does).

        Returns:
            A report whose ``artifacts`` maps ``"docker-compose.yml"`` to its rendered content
            when at least one component generated, and whose ``problems`` explain every
            component - and the whole run, if nothing generated - that did not.
        """
        graph = project.graph
        services: dict[str, dict[str, object]] = {}
        problems: list[GenerationProblem] = []
        volumes: dict[str, dict[str, object]] = {}

        for component_id in graph.topological_order():
            component = project.component(component_id)
            outcome = self._render_one(component)
            if isinstance(outcome, GenerationProblem):
                problems.append(outcome)
                continue
            services[component.id] = merge_structural_fields(
                outcome, component, project.connections_from(component.id)
            )
            volumes.update(named_volumes(component))

        _drop_dangling_dependencies(services)

        if not services:
            problems.append(
                GenerationProblem(
                    component_id=None,
                    message=(
                        "no component generated a service, so no docker-compose.yml was "
                        "produced. See the per-component problems above."
                    ),
                )
            )
            return GenerationReport(artifacts={}, problems=tuple(problems))

        document: dict[str, object] = {"services": services}
        if volumes:
            document["volumes"] = volumes
        content = yaml.safe_dump(document, sort_keys=True, default_flow_style=False)

        return GenerationReport(artifacts={"docker-compose.yml": content}, problems=tuple(problems))

    def _render_one(self, component: Component) -> dict[str, object] | GenerationProblem:
        source = self._templates.template_for(component.technology, DOCKER_COMPOSE_TARGET)
        if source is None:
            return GenerationProblem(
                component_id=component.id,
                message=(
                    f"{component.technology!r} declares no {DOCKER_COMPOSE_TARGET!r} template, "
                    f"so {component.id!r} was skipped"
                ),
            )
        try:
            return render_fragment(source, component)
        except RenderError as exc:
            return GenerationProblem(component_id=component.id, message=str(exc))


def _drop_dangling_dependencies(services: dict[str, dict[str, object]]) -> None:
    """Remove any ``depends_on`` entry naming a service that was skipped.

    Compose rejects a ``depends_on`` naming a service that does not exist in the file. A skipped
    component already produced its own ``GenerationProblem``; a dangling reference to it would
    just be a second, less useful error about the same cause.
    """
    for service in services.values():
        depends_on = service.get("depends_on")
        if not isinstance(depends_on, list):
            continue
        filtered = [target for target in depends_on if target in services]
        if filtered:
            service["depends_on"] = filtered
        else:
            del service["depends_on"]
