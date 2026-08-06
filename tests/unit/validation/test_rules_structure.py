"""Tests for the rules that need only the topology: graph shape and host ports."""

from __future__ import annotations

from dps.core.issues import Severity
from dps.core.model import Component, ConnectionRole, PortBinding, StackCategory
from dps.validation.rules.graph import CyclicDependencies, IsolatedComponents
from dps.validation.rules.ports import HostPortConflicts
from tests.unit.validation.builders import check, component, edge, project_of


class TestCyclicDependencies:
    rule = CyclicDependencies()

    def test_acyclic_project_is_clean(self) -> None:
        project = project_of([component("a"), component("b")], [edge("a", "b")])
        assert check(self.rule, project) == ()

    def test_a_cycle_is_an_error_naming_its_members(self) -> None:
        project = project_of(
            [component("a"), component("b"), component("c")],
            [edge("a", "b"), edge("b", "c"), edge("c", "a")],
        )
        (issue,) = check(self.rule, project)
        assert issue.rule == "graph.cycle"
        assert issue.severity is Severity.ERROR
        assert set(issue.components) == {"a", "b", "c"}

    def test_the_message_explains_why_a_cycle_matters(self) -> None:
        project = project_of([component("a"), component("b")], [edge("a", "b"), edge("b", "a")])
        (issue,) = check(self.rule, project)
        assert "none of them can start first" in issue.message
        assert "->" in issue.message, "the message should show the loop"
        assert issue.remedy

    def test_members_are_not_repeated(self) -> None:
        """The rendered cycle repeats its first element; the component list must not."""
        project = project_of([component("a"), component("b")], [edge("a", "b"), edge("b", "a")])
        (issue,) = check(self.rule, project)
        assert len(issue.components) == len(set(issue.components))

    def test_empty_project_is_clean(self) -> None:
        assert check(self.rule, project_of()) == ()


class TestIsolatedComponents:
    rule = IsolatedComponents()

    def test_a_connected_project_is_clean(self) -> None:
        project = project_of([component("a"), component("b")], [edge("a", "b")])
        assert check(self.rule, project) == ()

    def test_an_unwired_component_is_a_warning(self) -> None:
        project = project_of(
            [component("a"), component("b"), component("lonely")], [edge("a", "b")]
        )
        (issue,) = check(self.rule, project)
        assert issue.rule == "graph.isolated-component"
        assert issue.severity is Severity.WARNING
        assert issue.components == ("lonely",)

    def test_a_single_component_project_is_a_starting_point_not_an_oversight(self) -> None:
        assert check(self.rule, project_of([component("only")])) == ()

    def test_an_empty_project_is_clean(self) -> None:
        assert check(self.rule, project_of()) == ()

    def test_every_isolated_component_is_reported(self) -> None:
        project = project_of([component("a"), component("b"), component("c")])
        assert len(check(self.rule, project)) == 3

    def test_any_connection_role_counts_as_being_wired_up(self) -> None:
        """Documented simplification: every connection is an ordering constraint."""
        project = project_of(
            [component("a"), component("b")], [edge("a", "b", ConnectionRole.MONITORS)]
        )
        assert check(self.rule, project) == ()


def serving(component_id: str, host_port: int | None, protocol: str = "tcp") -> Component:
    """A component publishing one port."""
    return component(
        component_id,
        StackCategory.PROCESSING,
        ports=(
            PortBinding(
                name="web",
                container_port=8080,
                host_port=host_port,
                protocol=protocol,  # type: ignore[arg-type]
            ),
        ),
    )


class TestHostPortConflicts:
    rule = HostPortConflicts()

    def test_distinct_host_ports_are_clean(self) -> None:
        assert check(self.rule, project_of([serving("a", 8080), serving("b", 8081)])) == ()

    def test_the_same_host_port_twice_is_an_error(self) -> None:
        (issue,) = check(self.rule, project_of([serving("a", 8080), serving("b", 8080)]))
        assert issue.rule == "ports.host-conflict"
        assert issue.severity is Severity.ERROR
        assert issue.components == ("a", "b")
        assert "only the first to start will bind it" in issue.message

    def test_unpublished_ports_never_conflict(self) -> None:
        """Two components may both listen on 8080 internally; only host ports are exclusive."""
        assert check(self.rule, project_of([serving("a", None), serving("b", None)])) == ()

    def test_the_same_number_on_different_protocols_is_fine(self) -> None:
        project = project_of([serving("a", 8080, "tcp"), serving("b", 8080, "udp")])
        assert check(self.rule, project) == ()

    def test_three_way_conflict_names_all_of_them(self) -> None:
        project = project_of([serving("a", 80), serving("b", 80), serving("c", 80)])
        (issue,) = check(self.rule, project)
        assert issue.components == ("a", "b", "c")
        assert "3 components" in issue.message

    def test_two_ports_on_one_component_do_not_conflict_with_themselves(self) -> None:
        busy = component(
            "busy",
            ports=(
                PortBinding(name="http", container_port=80, host_port=8080),
                PortBinding(name="admin", container_port=81, host_port=8081),
            ),
        )
        assert check(self.rule, project_of([busy])) == ()

    def test_conflicts_are_reported_in_port_order(self) -> None:
        project = project_of(
            [serving("a", 9000), serving("b", 9000), serving("c", 8000), serving("d", 8000)]
        )
        assert [i.components for i in check(self.rule, project)] == [("c", "d"), ("a", "b")]


class TestRulesDeclareThemselves:
    def test_every_rule_has_a_namespaced_id_and_a_description(self) -> None:
        for rule in (CyclicDependencies(), IsolatedComponents(), HostPortConflicts()):
            assert "." in rule.id, "ids are namespaced, e.g. graph.cycle"
            assert rule.description.endswith(".")

    def test_issues_carry_the_id_of_the_rule_that_made_them(self) -> None:
        rule = IsolatedComponents()
        project = project_of([component("a"), component("b")])
        assert all(issue.rule == rule.id for issue in check(rule, project))
