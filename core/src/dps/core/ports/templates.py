"""The seam between the core and a plugin's artifact templates.

The core needs to ask "does this technology declare a template for this target" without knowing
anything about Jinja2, file paths, or how a plugin stores its templates (ADR-0003, ADR-0006). The
generation engine (``dps-generation``, M5) is an outer layer exactly like ``dps-validation`` and
``dps-recommendation``: it depends on ``dps-core`` only, and reaches the plugin world through a
Protocol the core declares and the plugin registry implements.

:class:`PermissiveTemplateProvider` is the default for a caller with no registry wired in. It
knows no templates, which is honest: without plugins, nothing can be rendered.
"""

from __future__ import annotations

from typing import Protocol, runtime_checkable

__all__ = [
    "PermissiveTemplateProvider",
    "TemplateProvider",
]


@runtime_checkable
class TemplateProvider(Protocol):
    """Answers what template a technology declares for one artifact target."""

    def template_for(self, technology: str, target: str) -> str | None:
        """Return the raw Jinja2 source for a technology's template at a target.

        Args:
            technology: The plugin identifier carried by ``Component.technology``.
            target: The artifact kind, e.g. ``"docker-compose"``.

        Returns:
            The template's raw source text, or ``None`` if the technology is unknown, declares no
            template for this target, or the declared template could not be read.
        """
        ...


class PermissiveTemplateProvider:
    """A provider that knows no templates.

    The default when no plugin registry is wired in. It is a real implementation rather than a
    ``None`` check scattered through the callers, so a call site can always depend on the port
    being present.
    """

    def template_for(self, technology: str, target: str) -> str | None:  # noqa: ARG002
        """Return ``None``: this provider knows no templates.

        Args:
            technology: Ignored.
            target: Ignored.

        Returns:
            Always ``None``.
        """
        return None
