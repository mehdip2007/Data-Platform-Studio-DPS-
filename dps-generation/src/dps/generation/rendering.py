"""Renders one plugin's Jinja2 template for one component.

Isolated from the composition algorithm in ``engine.py`` so a template failure - a syntax error,
an undefined variable, output that is not YAML - has exactly one place it is caught and turned
into a ``GenerationProblem``, instead of an engine that has to remember to wrap every render call.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import yaml
from jinja2 import Environment, TemplateError

if TYPE_CHECKING:
    from dps.core.model import Component

__all__ = ["RenderError", "component_context", "render_fragment"]

_ENV = Environment(autoescape=False, trim_blocks=True, lstrip_blocks=True)


class RenderError(Exception):
    """A plugin's template could not be rendered, or its output was not a YAML mapping."""


def component_context(component: Component) -> dict[str, Any]:
    """Build the context a plugin template renders against.

    Deliberately narrow: a plugin sees its own component's identity and settings, nothing about
    the rest of the project. The engine, not the template, owns ports, volumes, environment and
    dependencies (see the module docstring of ``dps.core.model.resources``).
    """
    return {
        "component": {
            "id": component.id,
            "technology": component.technology,
            "version": str(component.version) if component.version is not None else None,
            "display_name": component.display_name,
            "settings": dict(component.settings),
        }
    }


def render_fragment(source: str, component: Component) -> dict[str, Any]:
    """Render a plugin's template and parse it as a YAML mapping.

    Args:
        source: The template's raw Jinja2 source, as returned by
            ``TemplateProvider.template_for``.
        component: The component to render it for.

    Returns:
        The rendered fragment, parsed as a mapping of service-definition keys. An empty template
        renders to an empty mapping, not an error - a technology that needs nothing beyond what
        the engine adds is a legitimate case.

    Raises:
        RenderError: If the template does not compile or render, or its output is not a YAML
            mapping.
    """
    try:
        template = _ENV.from_string(source)
        rendered = template.render(**component_context(component))
    except TemplateError as exc:
        raise RenderError(
            f"template for {component.technology!r} (component {component.id!r}) could not be "
            f"rendered: {exc}"
        ) from exc

    try:
        parsed = yaml.safe_load(rendered)
    except yaml.YAMLError as exc:
        raise RenderError(
            f"template for {component.technology!r} (component {component.id!r}) did not render "
            f"valid YAML: {exc}"
        ) from exc

    if parsed is None:
        return {}
    if not isinstance(parsed, dict):
        raise RenderError(
            f"template for {component.technology!r} (component {component.id!r}) must render a "
            f"YAML mapping, got {type(parsed).__name__}"
        )
    return parsed
