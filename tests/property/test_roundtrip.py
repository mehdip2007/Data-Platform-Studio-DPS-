"""Property-based tests: whatever a project contains, it must survive a round-trip.

Example-based tests confirm the cases we thought of. These confirm the ones we did not - which
matters most for the codec, because a project file that loses a field is a silent corruption of
the single source of truth rather than a visible failure.
"""

from __future__ import annotations

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from dps.core.model import (
    Component,
    Connection,
    ConnectionRole,
    Environment,
    EnvironmentKind,
    PortBinding,
    Project,
    ResourceRequest,
    SecretRef,
    StackCategory,
    Volume,
)
from dps.core.serialization import dump_project, dump_project_json, load_project_text

slugs = st.from_regex(r"\A[a-z][a-z0-9-]{0,20}\Z")
secret_keys = st.from_regex(r"\A[A-Z][A-Z0-9_]{0,20}\Z")

# Exactly the text the model accepts: everything except the control and separator characters a
# project file cannot round-trip. Keeping this in step with UNREPRESENTABLE_TEXT is the point -
# it is what makes "anything the model accepts survives a round-trip" a real claim.
printable = st.characters(
    codec="utf-8",
    exclude_categories=("Cs", "Cc"),
    exclude_characters="\u2028\u2029",
    include_characters="\n\t",
)
text = st.text(alphabet=printable, max_size=40)
keys = st.text(alphabet=printable, min_size=1, max_size=8)
free_version = st.text(alphabet=printable, min_size=1, max_size=20).filter(str.strip)

json_values = st.recursive(
    st.none()
    | st.booleans()
    | st.integers(min_value=-(10**9), max_value=10**9)
    | st.floats(allow_nan=False, allow_infinity=False, width=32)
    | text,
    lambda children: st.lists(children, max_size=3) | st.dictionaries(keys, children, max_size=3),
    max_leaves=6,
)

settings_mappings = st.dictionaries(keys, json_values, max_size=4)


@st.composite
def components(draw: st.DrawFn, component_id: str) -> Component:
    volume_names = draw(st.lists(slugs, max_size=2, unique=True))
    port_names = draw(st.lists(slugs, max_size=2, unique=True))
    return Component(
        id=component_id,
        technology=draw(slugs),
        category=draw(st.sampled_from(StackCategory)),
        version=draw(st.none() | free_version),
        display_name=draw(text),
        description=draw(text),
        settings=draw(settings_mappings),
        resources=ResourceRequest(
            cpu=draw(
                st.none()
                | st.floats(min_value=0.1, max_value=64.0, allow_nan=False, allow_infinity=False)
            ),
            memory_mb=draw(st.none() | st.integers(min_value=1, max_value=1_000_000)),
            replicas=draw(st.integers(min_value=1, max_value=50)),
        ),
        volumes=tuple(
            Volume(name=name, mount_path=f"/mnt/{name}", persistent=draw(st.booleans()))
            for name in volume_names
        ),
        ports=tuple(
            PortBinding(name=name, container_port=draw(st.integers(min_value=1, max_value=65535)))
            for name in port_names
        ),
        secrets=tuple(
            SecretRef(key=key) for key in draw(st.lists(secret_keys, max_size=2, unique=True))
        ),
        tags=tuple(draw(st.lists(slugs, max_size=2, unique=True))),
    )


@st.composite
def projects(draw: st.DrawFn) -> Project:
    component_ids = draw(st.lists(slugs, min_size=0, max_size=5, unique=True))
    built = [draw(components(component_id)) for component_id in component_ids]

    edges: list[Connection] = []
    if len(component_ids) >= 2:
        pairs = draw(
            st.lists(
                st.tuples(
                    st.sampled_from(component_ids),
                    st.sampled_from(component_ids),
                    st.sampled_from(ConnectionRole),
                ),
                max_size=5,
            )
        )
        seen: set[tuple[str, str, str]] = set()
        for source, target, role in pairs:
            key = (source, target, role.value)
            if source != target and key not in seen:
                seen.add(key)
                edges.append(Connection(source=source, target=target, role=role))

    environment_names = draw(st.lists(slugs, max_size=2, unique=True))
    return Project(
        name=draw(slugs),
        display_name=draw(text),
        description=draw(text),
        version=draw(free_version),
        components=tuple(built),
        connections=tuple(edges),
        environments=tuple(
            Environment(name=name, kind=draw(st.sampled_from(EnvironmentKind)))
            for name in environment_names
        ),
        metadata=draw(settings_mappings),
    )


PROFILE = settings(
    max_examples=150,
    deadline=None,
    suppress_health_check=[HealthCheck.too_slow],
)


@PROFILE
@given(projects())
def test_yaml_round_trip_preserves_the_project(project: Project) -> None:
    assert load_project_text(dump_project(project)) == project


@PROFILE
@given(projects())
def test_json_round_trip_preserves_the_project(project: Project) -> None:
    assert load_project_text(dump_project_json(project)) == project


@PROFILE
@given(projects())
def test_dump_is_byte_stable(project: Project) -> None:
    rendered = dump_project(project)
    assert dump_project(load_project_text(rendered)) == rendered


@PROFILE
@given(projects())
def test_startup_order_contains_every_component_exactly_once(project: Project) -> None:
    graph = project.graph
    if graph.has_cycle():
        return
    order = graph.topological_order()
    assert sorted(order) == sorted(project.component_ids)


@PROFILE
@given(projects())
def test_dependencies_always_precede_their_dependents(project: Project) -> None:
    graph = project.graph
    if graph.has_cycle():
        return
    position = {component_id: index for index, component_id in enumerate(graph.topological_order())}
    for connection in project.connections:
        assert position[connection.target] < position[connection.source]
