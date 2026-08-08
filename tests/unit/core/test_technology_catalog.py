"""Tests for the technology-profile seam the core declares and M2 will implement."""

from __future__ import annotations

from dps.core.model.enums import StackCategory
from dps.core.ports import (
    DeploymentProfile,
    PermissiveTechnologyCatalog,
    TechnologyCatalog,
    TechnologyProfile,
)


class TestDeploymentProfile:
    def test_serializes_to_lowercase_slug(self) -> None:
        assert DeploymentProfile.OLTP.value == "oltp"
        assert DeploymentProfile.OLAP.value == "olap"

    def test_known_members_exist(self) -> None:
        members = {member.value for member in DeploymentProfile}
        assert {"oltp", "olap"}.issubset(members)


class TestTechnologyProfile:
    def test_construction_without_profile(self) -> None:
        profile = TechnologyProfile(technology="postgres", category=StackCategory.STORAGE)
        assert profile.profile is None

    def test_construction_with_profile(self) -> None:
        profile = TechnologyProfile(
            technology="postgres",
            category=StackCategory.STORAGE,
            profile=DeploymentProfile.OLTP,
        )
        assert profile.profile is DeploymentProfile.OLTP

    def test_is_an_immutable_value(self) -> None:
        profile = TechnologyProfile(technology="postgres", category=StackCategory.STORAGE)
        assert profile == TechnologyProfile(technology="postgres", category=StackCategory.STORAGE)
        assert hash(profile) == hash(
            TechnologyProfile(technology="postgres", category=StackCategory.STORAGE)
        )

    def test_absent_profile_equals_explicit_none(self) -> None:
        assert TechnologyProfile(
            technology="clickhouse", category=StackCategory.WAREHOUSE
        ) == TechnologyProfile(
            technology="clickhouse", category=StackCategory.WAREHOUSE, profile=None
        )


class TestPermissiveCatalog:
    def test_satisfies_the_protocol(self) -> None:
        catalog: TechnologyCatalog = PermissiveTechnologyCatalog()
        assert isinstance(catalog, TechnologyCatalog)

    def test_profiles_nothing(self) -> None:
        assert PermissiveTechnologyCatalog().profile_for("postgres") is None


class TestProtocolConformance:
    def test_a_plugin_style_catalog_satisfies_the_protocol(self) -> None:
        """The shape M2's registry will implement, checked here so the port cannot drift."""

        class FakeRegistry:
            def profile_for(self, technology: str) -> TechnologyProfile | None:
                if technology == "postgres":
                    return TechnologyProfile(
                        technology="postgres",
                        category=StackCategory.STORAGE,
                        profile=DeploymentProfile.OLTP,
                    )
                if technology == "clickhouse":
                    return TechnologyProfile(
                        technology="clickhouse",
                        category=StackCategory.WAREHOUSE,
                        profile=DeploymentProfile.OLAP,
                    )
                return None

            def technologies_in(self, category: StackCategory) -> tuple[TechnologyProfile, ...]:
                known = (self.profile_for("postgres"), self.profile_for("clickhouse"))
                return tuple(
                    profile
                    for profile in known
                    if profile is not None and profile.category == category
                )

        catalog: TechnologyCatalog = FakeRegistry()
        assert isinstance(catalog, TechnologyCatalog)

        postgres = catalog.profile_for("postgres")
        assert postgres is not None
        assert postgres.category is StackCategory.STORAGE
        assert postgres.profile is DeploymentProfile.OLTP

        clickhouse = catalog.profile_for("clickhouse")
        assert clickhouse is not None
        assert clickhouse.profile is DeploymentProfile.OLAP

        assert catalog.profile_for("unknown-tech") is None
