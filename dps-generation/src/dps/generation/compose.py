"""Merges the engine-owned structural fields into a plugin's rendered fragment.

These fields - ports, volumes, environment placeholders, resource limits, and startup order -
come from the Canonical Project Model, not from a plugin. A plugin owns only the
technology-specific parts of its service (``image``, ``command``, and any settings-derived
``environment`` it renders itself); the engine sets these on top, appending to ``environment``
rather than replacing it and overwriting everything else, because the model, not the plugin
author, is the source of truth for them (see the module docstrings of
``dps.core.model.resources``, ``.connection`` and ``.secrets``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from dps.core.model import Component, Connection

__all__ = ["merge_structural_fields", "named_volumes"]


def merge_structural_fields(
    fragment: dict[str, Any],
    component: Component,
    connections_from: tuple[Connection, ...],
) -> dict[str, Any]:
    """Return a copy of ``fragment`` with every engine-owned key set from the model.

    Args:
        fragment: The plugin's rendered fragment for this component.
        component: The component being assembled.
        connections_from: Every ``Connection`` whose ``source`` is this component. ``depends_on``
            is built from these; a target that did not end up in the final file is filtered out
            afterwards by the caller, once every component has been rendered.

    Returns:
        A new mapping: ``fragment`` plus ``ports``, ``volumes``, ``environment``, ``deploy`` and
        ``depends_on``, each set only when the model has something to contribute.
    """
    service = dict(fragment)

    ports = _ports(component)
    if ports:
        service["ports"] = ports

    volumes = _volume_mounts(component)
    if volumes:
        service["volumes"] = volumes

    env = _environment(component)
    if env:
        service["environment"] = [*service.get("environment", []), *env]

    deploy = _deploy(component)
    if deploy:
        service["deploy"] = deploy

    depends_on = sorted({connection.target for connection in connections_from})
    if depends_on:
        service["depends_on"] = depends_on

    return service


def named_volumes(component: Component) -> dict[str, dict[str, Any]]:
    """The top-level ``volumes:`` entries this component's persistent volumes need."""
    return {
        f"{component.id}-{volume.name}": {} for volume in component.volumes if volume.persistent
    }


def _ports(component: Component) -> list[str]:
    mappings = []
    for port in component.ports:
        if port.host_port is not None:
            mappings.append(f"{port.host_port}:{port.container_port}/{port.protocol}")
        else:
            mappings.append(f"{port.container_port}/{port.protocol}")
    return mappings


def _volume_mounts(component: Component) -> list[str]:
    return [
        f"{component.id}-{volume.name}:{volume.mount_path}"
        if volume.persistent
        else volume.mount_path
        for volume in component.volumes
    ]


def _environment(component: Component) -> list[str]:
    return [f"{secret.key}=${{{secret.key}}}" for secret in component.secrets]


def _deploy(component: Component) -> dict[str, Any]:
    deploy: dict[str, Any] = {}
    resources = component.resources
    limits: dict[str, Any] = {}
    if resources.cpu is not None:
        limits["cpus"] = str(resources.cpu)
    if resources.memory_mb is not None:
        limits["memory"] = f"{resources.memory_mb}M"
    if limits:
        deploy["resources"] = {"limits": limits}
    if resources.replicas > 1:
        deploy["replicas"] = resources.replicas
    return deploy
