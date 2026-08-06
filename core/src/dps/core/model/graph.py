"""A read-only topology view over a project's components and connections.

This is the one place in the model layer that runs an algorithm, and it is here rather than in
the validation engine (M3) on purpose. Reachability and startup order are *structural facts* that
follow from the shape of the graph alone - every consumer of the model needs them, and none of
them is a compatibility rule. "Kafka has no consumers" is a rule and belongs to the validator;
"nothing can start first" is a property of the graph and belongs here.

The graph is derived, never stored: :attr:`dps.core.model.project.Project.graph` builds a fresh
one on each access, so it can never disagree with the project it came from.
"""

from __future__ import annotations

import heapq
from collections.abc import Iterable, Mapping

from dps.core.errors import CyclicDependencyError
from dps.core.model.component import Component
from dps.core.model.connection import Connection
from dps.core.model.primitives import ComponentId

__all__ = ["ProjectGraph"]


class ProjectGraph:
    """Adjacency and ordering over a set of components and connections.

    Every connection is treated as an ordering constraint: ``source`` uses ``target``, therefore
    ``target`` must be available first. That is a simplification - a monitoring component does
    not strictly need its subject to be running before it starts - and it is recorded as a known
    limitation rather than papered over. See docs/project-model/limitations.md.
    """

    __slots__ = ("_dependencies", "_dependents", "_node_ids")

    def __init__(self, components: Iterable[Component], connections: Iterable[Connection]) -> None:
        self._node_ids: tuple[ComponentId, ...] = tuple(component.id for component in components)
        dependencies: dict[ComponentId, set[ComponentId]] = {
            node_id: set() for node_id in self._node_ids
        }
        dependents: dict[ComponentId, set[ComponentId]] = {
            node_id: set() for node_id in self._node_ids
        }
        for connection in connections:
            dependencies[connection.source].add(connection.target)
            dependents[connection.target].add(connection.source)
        self._dependencies: Mapping[ComponentId, frozenset[ComponentId]] = {
            key: frozenset(value) for key, value in dependencies.items()
        }
        self._dependents: Mapping[ComponentId, frozenset[ComponentId]] = {
            key: frozenset(value) for key, value in dependents.items()
        }

    @property
    def node_ids(self) -> tuple[ComponentId, ...]:
        """Component ids in project order."""
        return self._node_ids

    def dependencies_of(self, component_id: ComponentId) -> tuple[ComponentId, ...]:
        """Components that ``component_id`` uses, sorted by id.

        Args:
            component_id: The component to inspect.

        Returns:
            The ids this component depends on, or an empty tuple if it is not in the graph.
        """
        return tuple(sorted(self._dependencies.get(component_id, frozenset())))

    def dependents_of(self, component_id: ComponentId) -> tuple[ComponentId, ...]:
        """Components that use ``component_id``, sorted by id.

        Args:
            component_id: The component to inspect.

        Returns:
            The ids that depend on this component, or an empty tuple if it is not in the graph.
        """
        return tuple(sorted(self._dependents.get(component_id, frozenset())))

    def is_isolated(self, component_id: ComponentId) -> bool:
        """Whether a component has no connections at all in either direction.

        Args:
            component_id: The component to inspect.

        Returns:
            True when nothing uses the component and it uses nothing.
        """
        return not self.dependencies_of(component_id) and not self.dependents_of(component_id)

    def topological_order(self) -> tuple[ComponentId, ...]:
        """Component ids in startup order: every component appears after everything it uses.

        Ties are broken alphabetically so the order - and therefore every artifact generated
        from it - is byte-stable across runs and machines.

        Returns:
            All component ids, dependencies first.

        Raises:
            CyclicDependencyError: If the graph contains a cycle, in which case no valid startup
                order exists. The error names the components involved.
        """
        ordered, unresolved = self._kahn()
        if unresolved:
            raise CyclicDependencyError(self._find_cycle(unresolved))
        return ordered

    def cycle(self) -> tuple[ComponentId, ...] | None:
        """Return one dependency cycle, or ``None`` if the graph is acyclic.

        The data counterpart of :meth:`topological_order`. A validation rule needs the cycle
        *as a value* so it can report which components are involved; catching an exception to
        obtain data reads badly and makes the rule harder to test.

        Returns:
            The component ids forming a cycle, first id repeated at the end, or ``None``.
        """
        _, unresolved = self._kahn()
        return self._find_cycle(unresolved) if unresolved else None

    def has_cycle(self) -> bool:
        """Whether the graph contains a dependency cycle.

        Returns:
            True if at least one cycle exists.
        """
        return self.cycle() is not None

    def _kahn(self) -> tuple[tuple[ComponentId, ...], frozenset[ComponentId]]:
        """Kahn's algorithm, returning what it ordered and what it could not.

        Ties are broken alphabetically so the order - and therefore every artifact generated from
        it - is byte-stable across runs and machines.

        Returns:
            The ordered ids, and the ids no ordering could place because they sit in a cycle.
        """
        remaining = {node_id: len(self._dependencies[node_id]) for node_id in self._node_ids}
        ready = [node_id for node_id, count in remaining.items() if count == 0]
        heapq.heapify(ready)

        ordered: list[ComponentId] = []
        while ready:
            node_id = heapq.heappop(ready)
            ordered.append(node_id)
            for dependent in sorted(self._dependents[node_id]):
                remaining[dependent] -= 1
                if remaining[dependent] == 0:
                    heapq.heappush(ready, dependent)

        return tuple(ordered), frozenset(self._node_ids) - frozenset(ordered)

    def _find_cycle(self, candidates: frozenset[ComponentId]) -> tuple[ComponentId, ...]:
        """Return one concrete cycle among ``candidates``, so the error can name names."""
        path: list[ComponentId] = []
        on_path: set[ComponentId] = set()
        visited: set[ComponentId] = set()

        def walk(node_id: ComponentId) -> tuple[ComponentId, ...] | None:
            visited.add(node_id)
            path.append(node_id)
            on_path.add(node_id)
            for next_id in sorted(self._dependencies[node_id] & candidates):
                if next_id in on_path:
                    start = path.index(next_id)
                    return (*path[start:], next_id)
                if next_id not in visited:
                    found = walk(next_id)
                    if found is not None:
                        return found
            path.pop()
            on_path.discard(node_id)
            return None

        for node_id in sorted(candidates):
            if node_id not in visited:
                cycle = walk(node_id)
                if cycle is not None:
                    return cycle
        return tuple(sorted(candidates))  # pragma: no cover - unreachable given a real cycle
