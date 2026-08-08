"""Tests for ``SuggestKnownTechnology``, the only rule allowed to propose a technology swap."""

from __future__ import annotations

from dps.core.issues import Issue
from dps.core.model import StackCategory
from dps.recommendation.rules.technology import SuggestKnownTechnology
from dps.recommendation.suggestion import UpdateComponentTechnology
from tests.unit.recommendation.builders import FakeCatalog, component, project_of, propose

C = StackCategory

RULE = SuggestKnownTechnology()


def unknown_technology(component_id: str) -> Issue:
    return Issue(rule="technology.unknown", message="m", components=(component_id,))


class TestTheRuleItself:
    def test_has_a_namespaced_id_and_a_description(self) -> None:
        assert RULE.id == "recommend.known-technology"
        assert RULE.description.endswith(".")

    def test_addresses_technology_unknown(self) -> None:
        assert RULE.addresses == "technology.unknown"


class TestProposing:
    def test_proposes_nothing_without_the_issue(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(postgres=C.STORAGE)
        assert propose(RULE, project, issues=(), catalog=catalog) == ()

    def test_proposes_nothing_when_the_catalog_knows_no_alternative(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        assert propose(RULE, project, [unknown_technology("db")], catalog=FakeCatalog()) == ()

    def test_proposes_an_installed_technology_in_the_same_category(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(postgres=C.STORAGE)

        (suggestion,) = propose(RULE, project, [unknown_technology("db")], catalog=catalog)

        assert isinstance(suggestion, UpdateComponentTechnology)
        assert suggestion.component_id == "db"
        assert suggestion.technology == "postgres"
        assert suggestion.rule == RULE.id

    def test_a_technology_in_a_different_category_is_not_proposed(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(kafka=C.STREAMING)
        assert propose(RULE, project, [unknown_technology("db")], catalog=catalog) == ()

    def test_the_components_own_current_technology_is_never_proposed(self) -> None:
        """Even if the catalog happens to know a profile under the same name."""
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(**{"mystery-db": C.STORAGE, "postgres": C.STORAGE})

        suggestions = propose(RULE, project, [unknown_technology("db")], catalog=catalog)

        assert all(isinstance(s, UpdateComponentTechnology) for s in suggestions)
        assert {s.technology for s in suggestions if isinstance(s, UpdateComponentTechnology)} == {
            "postgres"
        }

    def test_every_installed_alternative_gets_its_own_suggestion(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(postgres=C.STORAGE, mysql=C.STORAGE)

        suggestions = propose(RULE, project, [unknown_technology("db")], catalog=catalog)

        assert all(isinstance(s, UpdateComponentTechnology) for s in suggestions)
        assert {s.technology for s in suggestions if isinstance(s, UpdateComponentTechnology)} == {
            "postgres",
            "mysql",
        }

    def test_suggestion_id_is_stable_and_descriptive(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(postgres=C.STORAGE)

        (suggestion,) = propose(RULE, project, [unknown_technology("db")], catalog=catalog)

        assert suggestion.id == "recommend.known-technology:db:postgres"

    def test_summary_names_the_component_both_technologies_and_the_category(self) -> None:
        project = project_of([component("db", C.STORAGE, technology="mystery-db")])
        catalog = FakeCatalog.of(postgres=C.STORAGE)

        (suggestion,) = propose(RULE, project, [unknown_technology("db")], catalog=catalog)

        assert "'db'" in suggestion.summary
        assert "'mystery-db'" in suggestion.summary
        assert "'postgres'" in suggestion.summary
        assert "storage" in suggestion.summary

    def test_each_flagged_component_is_handled_independently(self) -> None:
        project = project_of(
            [
                component("db1", C.STORAGE, technology="mystery-db"),
                component("db2", C.STORAGE, technology="another-mystery"),
            ]
        )
        catalog = FakeCatalog.of(postgres=C.STORAGE)

        suggestions = propose(
            RULE,
            project,
            [unknown_technology("db1"), unknown_technology("db2")],
            catalog=catalog,
        )

        assert all(isinstance(s, UpdateComponentTechnology) for s in suggestions)
        assert {
            s.component_id for s in suggestions if isinstance(s, UpdateComponentTechnology)
        } == {"db1", "db2"}
