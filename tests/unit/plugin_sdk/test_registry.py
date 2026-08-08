"""Tests for plugin discovery and the registry: conflict resolution and port implementations."""

from __future__ import annotations

import textwrap
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest

from dps.core.issues import Issue
from dps.core.model import Component, Project
from dps.core.model.enums import StackCategory
from dps.core.ports import ComponentRuleProvider, context_for
from dps.core.ports.settings_schema import SettingsSchemaResolver
from dps.core.ports.technology_catalog import (
    DeploymentProfile,
    TechnologyCatalog,
)
from dps.core.ports.templates import TemplateProvider
from dps.plugin_sdk.errors import DuplicatePluginError, StrictModeError
from dps.plugin_sdk.manifest import Manifest, load_manifest
from dps.plugin_sdk.registry import Registry
from dps.plugin_sdk.sources import (
    DiscoveredPlugin,
    DiscoveryItem,
    FilesystemSource,
    PluginLoadFailure,
    PluginOrigin,
)


def _make_manifest(
    name: str = "postgres",
    category: StackCategory = StackCategory.STORAGE,
    profile: DeploymentProfile | None = DeploymentProfile.OLTP,
    plugin_dir: Path | None = None,
) -> Manifest:
    return Manifest(
        name=name,
        version="0.1",
        manifest_version=1,
        category=category,
        plugin_dir=plugin_dir or Path("/tmp/postgres"),
        profile=profile,
    )


class _FakeSource:
    """A source yielding a fixed list of items, for deterministic tests."""

    def __init__(self, items: Sequence[DiscoveryItem]) -> None:
        self._items = items

    def discover(self) -> Iterator[DiscoveryItem]:
        return iter(self._items)


def _discovered(
    name: str,
    origin: PluginOrigin = PluginOrigin.FILESYSTEM,
    source: str | None = None,
    category: StackCategory = StackCategory.STORAGE,
    profile: DeploymentProfile | None = DeploymentProfile.OLTP,
) -> DiscoveredPlugin:
    return DiscoveredPlugin(
        manifest=_make_manifest(name=name, category=category, profile=profile),
        source=source or f"{origin}:{name}",
        origin=origin,
    )


class TestRegistryIsBothPorts:
    def test_satisfies_settings_schema_resolver(self) -> None:
        registry: SettingsSchemaResolver = Registry(sources=[])
        assert isinstance(registry, SettingsSchemaResolver)

    def test_satisfies_technology_catalog(self) -> None:
        registry: TechnologyCatalog = Registry(sources=[])
        assert isinstance(registry, TechnologyCatalog)

    def test_satisfies_template_provider(self) -> None:
        registry: TemplateProvider = Registry(sources=[])
        assert isinstance(registry, TemplateProvider)


class TestConflictResolution:
    def test_filesystem_wins_over_entrypoint(self) -> None:
        fs = _discovered(
            "postgres", origin=PluginOrigin.FILESYSTEM, source="filesystem:./plugins/postgres"
        )
        ep = _discovered(
            "postgres", origin=PluginOrigin.ENTRY_POINT, source="entrypoint:dps-plugin-postgres"
        )
        registry = Registry(sources=[_FakeSource([fs, ep])])
        registry.load()
        plugins = registry.plugins()
        assert len(plugins) == 1
        assert plugins[0].origin is PluginOrigin.FILESYSTEM
        assert plugins[0].source == "filesystem:./plugins/postgres"
        assert "entrypoint:dps-plugin-postgres" in plugins[0].shadowed_by

    def test_single_plugin_has_no_shadowing(self) -> None:
        plugin = _discovered("postgres")
        registry = Registry(sources=[_FakeSource([plugin])])
        registry.load()
        resolved = registry.plugins()[0]
        assert resolved.shadowed_by == ()

    def test_strict_mode_raises_on_conflict(self) -> None:
        fs = _discovered("postgres", origin=PluginOrigin.FILESYSTEM)
        ep = _discovered("postgres", origin=PluginOrigin.ENTRY_POINT)
        registry = Registry(sources=[_FakeSource([fs, ep])], strict=True)
        with pytest.raises(DuplicatePluginError, match="multiple sources"):
            registry.load()

    def test_three_way_conflict_records_both_losers(self) -> None:
        plugins = [
            _discovered("pg", origin=PluginOrigin.FILESYSTEM, source="filesystem:./plugins/pg"),
            _discovered("pg", origin=PluginOrigin.ENTRY_POINT, source="entrypoint:dps-plugin-pg"),
            _discovered(
                "pg", origin=PluginOrigin.ENTRY_POINT, source="entrypoint:dps-plugin-pg-alt"
            ),
        ]
        registry = Registry(sources=[_FakeSource(plugins)])
        registry.load()
        resolved = registry.plugins()[0]
        assert resolved.origin is PluginOrigin.FILESYSTEM
        assert len(resolved.shadowed_by) == 2


class TestTechnologyCatalogPort:
    def test_profile_for_known_technology(self) -> None:
        plugin = _discovered(
            "clickhouse",
            category=StackCategory.WAREHOUSE,
            profile=DeploymentProfile.OLAP,
        )
        registry = Registry(sources=[_FakeSource([plugin])])
        profile = registry.profile_for("clickhouse")
        assert profile is not None
        assert profile.category is StackCategory.WAREHOUSE
        assert profile.profile is DeploymentProfile.OLAP

    def test_profile_for_unknown_technology_returns_none(self) -> None:
        registry = Registry(sources=[])
        assert registry.profile_for("nope") is None

    def test_profile_for_no_hint(self) -> None:
        plugin = _discovered("kafka", category=StackCategory.STREAMING, profile=None)
        registry = Registry(sources=[_FakeSource([plugin])])
        profile = registry.profile_for("kafka")
        assert profile is not None
        assert profile.profile is None


class TestSettingsSchemaResolverPort:
    def test_schema_for_inline(self) -> None:
        manifest = Manifest(
            name="pg",
            version="0.1",
            manifest_version=1,
            category=StackCategory.STORAGE,
            plugin_dir=Path("/tmp/pg"),
            settings_schema_inline={"type": "object", "properties": {"port": {"type": "integer"}}},
        )
        discovered = DiscoveredPlugin(
            manifest=manifest, source="test", origin=PluginOrigin.FILESYSTEM
        )
        registry = Registry(sources=[_FakeSource([discovered])])
        schema = registry.schema_for("pg")
        assert schema is not None
        assert schema["type"] == "object"

    def test_schema_for_unknown_returns_none(self) -> None:
        registry = Registry(sources=[])
        assert registry.schema_for("nope") is None

    def test_validate_settings_passes_valid(self) -> None:
        manifest = Manifest(
            name="pg",
            version="0.1",
            manifest_version=1,
            category=StackCategory.STORAGE,
            plugin_dir=Path("/tmp/pg"),
            settings_schema_inline={
                "type": "object",
                "properties": {"port": {"type": "integer"}},
                "required": ["port"],
            },
        )
        discovered = DiscoveredPlugin(
            manifest=manifest, source="test", origin=PluginOrigin.FILESYSTEM
        )
        registry = Registry(sources=[_FakeSource([discovered])])
        assert registry.validate_settings("pg", {"port": 5432}) == ()

    def test_validate_settings_reports_invalid(self) -> None:
        manifest = Manifest(
            name="pg",
            version="0.1",
            manifest_version=1,
            category=StackCategory.STORAGE,
            plugin_dir=Path("/tmp/pg"),
            settings_schema_inline={
                "type": "object",
                "properties": {"port": {"type": "integer"}},
                "required": ["port"],
            },
        )
        discovered = DiscoveredPlugin(
            manifest=manifest, source="test", origin=PluginOrigin.FILESYSTEM
        )
        registry = Registry(sources=[_FakeSource([discovered])])
        issues = registry.validate_settings("pg", {"port": "not-a-number"})
        assert len(issues) == 1
        assert "port" in issues[0].path

    def test_validate_settings_unknown_technology_is_an_issue(self) -> None:
        """A typo in Component.technology must not read as "no problems"."""
        registry = Registry(sources=[])
        issues = registry.validate_settings("postgress", {"anything": 1})
        assert len(issues) == 1
        assert "no plugin provides technology 'postgress'" in issues[0].message

    def test_validate_settings_known_plugin_without_a_schema_accepts_anything(self) -> None:
        """A plugin that declares no schema has nothing to say about its settings."""
        discovered = DiscoveredPlugin(
            manifest=_make_manifest(name="pg"), source="test", origin=PluginOrigin.FILESYSTEM
        )
        registry = Registry(sources=[_FakeSource([discovered])])
        assert registry.validate_settings("pg", {"anything": 1}) == ()


class TestRegistryInspection:
    def test_len_and_contains_and_iter(self) -> None:
        plugins = [_discovered("alpha"), _discovered("beta")]
        registry = Registry(sources=[_FakeSource(plugins)])
        assert len(registry) == 2
        assert "alpha" in registry
        assert "gamma" not in registry
        names = [p.manifest.name for p in registry]
        assert names == ["alpha", "beta"]  # sorted

    def test_load_is_idempotent(self) -> None:
        plugin = _discovered("pg")
        registry = Registry(sources=[_FakeSource([plugin])])
        registry.load()
        registry.load()  # second call must not duplicate or error
        assert len(registry) == 1


def _failure(source: str = "filesystem:/tmp/broken", reason: str = "boom") -> PluginLoadFailure:
    return PluginLoadFailure(source=source, origin=PluginOrigin.FILESYSTEM, reason=reason)


def _write_plugin(root: Path, name: str, body: str) -> Path:
    plugin_dir = root / name
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / "plugin.yaml").write_text(body, encoding="utf-8")
    return plugin_dir


class TestPrecedence:
    """Filesystem beats entry point; within one origin, whoever was yielded first wins."""

    def test_filesystem_wins_even_when_yielded_last(self) -> None:
        ep = _discovered("pg", origin=PluginOrigin.ENTRY_POINT, source="entrypoint:pg")
        fs = _discovered("pg", origin=PluginOrigin.FILESYSTEM, source="filesystem:/late/pg")
        registry = Registry(sources=[_FakeSource([ep, fs])])
        assert registry.plugins()[0].source == "filesystem:/late/pg"

    def test_earlier_search_path_beats_later_one(self) -> None:
        """The reason filesystem discovery exists: a local plugin overrides a user-global one."""
        local = _discovered("pg", source="filesystem:/zz-project/plugins/pg")
        user = _discovered("pg", source="filesystem:/aa-home/.dps/plugins/pg")
        registry = Registry(sources=[_FakeSource([local, user])])
        resolved = registry.plugins()[0]
        assert resolved.source == "filesystem:/zz-project/plugins/pg"
        assert resolved.shadowed_by == ("filesystem:/aa-home/.dps/plugins/pg",)

    def test_precedence_does_not_depend_on_path_spelling(self) -> None:
        """Alphabetical ordering by path would silently invert this pair."""
        first = _discovered("pg", source="filesystem:/aaa/pg")
        second = _discovered("pg", source="filesystem:/zzz/pg")
        assert Registry(sources=[_FakeSource([first, second])]).plugins()[0].source == (
            "filesystem:/aaa/pg"
        )
        assert Registry(sources=[_FakeSource([second, first])]).plugins()[0].source == (
            "filesystem:/zzz/pg"
        )


class TestLoadFailuresAreCollected:
    def test_failures_are_reported_not_swallowed(self) -> None:
        registry = Registry(sources=[_FakeSource([_failure(reason="manifest is nonsense")])])
        failures = registry.load_failures()
        assert len(failures) == 1
        assert "nonsense" in failures[0].reason

    def test_a_failure_does_not_stop_a_good_plugin_loading(self) -> None:
        registry = Registry(sources=[_FakeSource([_failure(), _discovered("pg")])])
        assert len(registry) == 1
        assert len(registry.load_failures()) == 1

    def test_no_failures_is_the_healthy_case(self) -> None:
        assert Registry(sources=[_FakeSource([_discovered("pg")])]).load_failures() == ()

    def test_strict_mode_makes_a_load_failure_fatal(self) -> None:
        registry = Registry(sources=[_FakeSource([_failure(reason="bad")])], strict=True)
        with pytest.raises(StrictModeError, match="strict-plugins"):
            registry.load()


class TestSettingsSchemaFromFile:
    def test_valid_schema_file_is_loaded(self, tmp_path: Path) -> None:
        plugin = _write_plugin(
            tmp_path,
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "settings_schema: settings.json\n",
        )
        (plugin / "settings.json").write_text(
            '{"type": "object", "properties": {"port": {"type": "integer"}}}', encoding="utf-8"
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        assert registry.load_failures() == ()
        assert registry.validate_settings("pg", {"port": 5432}) == ()
        assert len(registry.validate_settings("pg", {"port": "nope"})) == 1

    @pytest.mark.parametrize(
        ("contents", "expected"),
        [
            ('{"type": "object", NOT JSON', "not valid JSON"),
            ("[1, 2, 3]", "expected a JSON object"),
        ],
    )
    def test_unreadable_schema_is_a_failure_not_a_free_pass(
        self, tmp_path: Path, contents: str, expected: str
    ) -> None:
        """A declared-but-broken schema must never behave like "no schema"."""
        plugin = _write_plugin(
            tmp_path,
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "settings_schema: settings.json\n",
        )
        (plugin / "settings.json").write_text(contents, encoding="utf-8")
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        failures = registry.load_failures()
        assert len(failures) == 1
        assert expected in failures[0].reason
        assert registry.schema_for("pg") is None

    def test_missing_schema_file_is_a_failure(self, tmp_path: Path) -> None:
        _write_plugin(
            tmp_path,
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "settings_schema: absent.json\n",
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        assert len(registry.load_failures()) == 1
        assert "could not be read" in registry.load_failures()[0].reason

    def test_symlink_swapped_after_parse_is_still_confined(self, tmp_path: Path) -> None:
        """Parse-time confinement alone would let this through."""
        outside = tmp_path / "outside.json"
        outside.write_text('{"stolen": true}', encoding="utf-8")
        plugin = _write_plugin(
            tmp_path / "root",
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "settings_schema: settings.json\n",
        )
        (plugin / "settings.json").write_text('{"type": "object"}', encoding="utf-8")
        manifest = load_manifest(plugin)  # confined at parse time: fine

        (plugin / "settings.json").unlink()
        (plugin / "settings.json").symlink_to(outside)

        discovered = DiscoveredPlugin(
            manifest=manifest, source="test", origin=PluginOrigin.FILESYSTEM
        )
        registry = Registry(sources=[_FakeSource([discovered])])
        assert registry.schema_for("pg") is None
        assert "outside the plugin directory" in registry.load_failures()[0].reason

    def test_strict_mode_makes_a_broken_schema_fatal(self, tmp_path: Path) -> None:
        plugin = _write_plugin(
            tmp_path,
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "settings_schema: settings.json\n",
        )
        (plugin / "settings.json").write_text("not json", encoding="utf-8")
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)], strict=True)
        with pytest.raises(StrictModeError):
            registry.load()


class TestWarnings:
    def test_unknown_profile_is_kept_and_warned_about(self, tmp_path: Path) -> None:
        _write_plugin(
            tmp_path,
            "vec",
            "name: vec\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "profile: vector-search\n",
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        plugin = registry.plugins()[0]
        assert plugin.manifest.profile is None
        assert plugin.manifest.profile_raw == "vector-search"
        assert plugin.manifest.has_unknown_profile
        assert any("vector-search" in w for w in plugin.warnings)

    def test_a_known_profile_produces_no_warning(self) -> None:
        registry = Registry(sources=[_FakeSource([_discovered("pg")])])
        assert registry.plugins()[0].warnings == ()

    def test_unknown_profile_still_yields_no_hint_to_the_core(self, tmp_path: Path) -> None:
        _write_plugin(
            tmp_path,
            "vec",
            "name: vec\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "profile: vector-search\n",
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        profile = registry.profile_for("vec")
        assert profile is not None
        assert profile.profile is None


class TestLookupAndReload:
    def test_get_returns_a_plugin_or_none(self) -> None:
        registry = Registry(sources=[_FakeSource([_discovered("pg")])])
        found = registry.get("pg")
        assert found is not None
        assert found.manifest.name == "pg"
        assert registry.get("nope") is None

    def test_reload_picks_up_a_plugin_added_since(self, tmp_path: Path) -> None:
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        assert len(registry) == 0

        _write_plugin(
            tmp_path, "late", "name: late\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
        )
        assert len(registry) == 0, "load() caches, so nothing changes without reload()"

        registry.reload()
        assert len(registry) == 1

    def test_reload_clears_stale_failures(self, tmp_path: Path) -> None:
        _write_plugin(tmp_path, "broken", "name: broken\n")
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        assert len(registry.load_failures()) == 1

        (tmp_path / "broken" / "plugin.yaml").write_text(
            "name: broken\nversion: '1'\nmanifest_version: 1\ncategory: storage\n", encoding="utf-8"
        )
        registry.reload()
        assert registry.load_failures() == ()
        assert len(registry) == 1


class TestComponentRuleProviderPort:
    """The registry runs a plugin's own rules, and never lets a bad plugin take down the run."""

    @staticmethod
    def _plugin(tmp_path: Path, module_body: str | None, *, python_module: str = "rules") -> Path:
        plugin_dir = tmp_path / "fake"
        plugin_dir.mkdir(parents=True, exist_ok=True)
        manifest = "name: fake\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
        if module_body is not None or python_module:
            manifest += f"python_module: {python_module}\n"
        (plugin_dir / "plugin.yaml").write_text(manifest, encoding="utf-8")
        if module_body is not None:
            (plugin_dir / f"{python_module}.py").write_text(
                textwrap.dedent(module_body), encoding="utf-8"
            )
        return plugin_dir

    @staticmethod
    def _project() -> Project:
        return Project(name="demo").with_component(
            Component(id="db", technology="fake", category=StackCategory.STORAGE)
        )

    def _run(self, tmp_path: Path, module_body: str | None, **kwargs: str) -> tuple[Issue, ...]:
        self._plugin(tmp_path, module_body, **kwargs)
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        project = self._project()
        return registry.issues_for(project.component("db"), context_for(project))

    def test_satisfies_the_protocol(self) -> None:
        assert isinstance(Registry(sources=[]), ComponentRuleProvider)

    def test_a_plugin_rule_runs_and_is_attributed_to_the_component(self, tmp_path: Path) -> None:
        issues = self._run(
            tmp_path,
            """
            from dps.core.issues import Issue, Severity

            class Rules:
                def validate(self, component, context):
                    return (Issue(rule="fake.rule", message="hello", severity=Severity.WARNING),)

            def get_rules():
                return Rules()
            """,
        )
        assert len(issues) == 1
        assert issues[0].rule == "fake.rule"
        assert issues[0].components == ("db",), "the registry attributes the component"

    def test_a_rule_can_see_the_whole_project(self, tmp_path: Path) -> None:
        """The reason RuleContext exists: a plugin may reason about its neighbours."""
        issues = self._run(
            tmp_path,
            """
            from dps.core.issues import Issue

            class Rules:
                def validate(self, component, context):
                    return (
                        Issue(
                            rule="fake.neighbours",
                            message=f"project has {len(context.project.components)} component(s)",
                        ),
                    )

            def get_rules():
                return Rules()
            """,
        )
        assert "1 component(s)" in issues[0].message

    def test_no_plugin_means_no_rules(self) -> None:
        project = self._project()
        registry = Registry(sources=[])
        assert registry.issues_for(project.component("db"), context_for(project)) == ()

    def test_a_plugin_without_a_capability_module_contributes_nothing(self, tmp_path: Path) -> None:
        plugin_dir = tmp_path / "fake"
        plugin_dir.mkdir()
        (plugin_dir / "plugin.yaml").write_text(
            "name: fake\nversion: '1'\nmanifest_version: 1\ncategory: storage\n", encoding="utf-8"
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        project = self._project()
        assert registry.issues_for(project.component("db"), context_for(project)) == ()

    def test_unloadable_rules_become_an_issue_not_an_exception(self, tmp_path: Path) -> None:
        issues = self._run(tmp_path, "VALUE = 1\n")
        assert len(issues) == 1
        assert issues[0].rule == "plugin.rules-unavailable"
        assert issues[0].components == ("db",)
        assert "defines no get_rules" in issues[0].message
        assert "maintainer" in issues[0].remedy

    def test_a_rule_that_raises_becomes_an_issue_not_a_crash(self, tmp_path: Path) -> None:
        issues = self._run(
            tmp_path,
            """
            class Rules:
                def validate(self, component, context):
                    raise RuntimeError("plugin bug")

            def get_rules():
                return Rules()
            """,
        )
        assert len(issues) == 1
        assert issues[0].rule == "plugin.rule-raised"
        assert "RuntimeError: plugin bug" in issues[0].message
        assert "not by raising" in issues[0].message

    def test_rules_are_loaded_once_and_cached(self, tmp_path: Path) -> None:
        self._plugin(
            tmp_path,
            """
            from dps.core.issues import Issue

            LOADS = []

            class Rules:
                def validate(self, component, context):
                    return (Issue(rule="fake.count", message=f"{len(LOADS)}"),)

            def get_rules():
                LOADS.append(1)
                return Rules()
            """,
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        project = self._project()
        component = project.component("db")
        context = context_for(project)
        registry.issues_for(component, context)
        second = registry.issues_for(component, context)
        assert second[0].message == "1", "get_rules() must not run again on the second call"

    def test_reload_drops_cached_rules(self, tmp_path: Path) -> None:
        self._plugin(tmp_path, "VALUE = 1\n")
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        project = self._project()
        assert registry.issues_for(project.component("db"), context_for(project))[0].rule == (
            "plugin.rules-unavailable"
        )

        (tmp_path / "fake" / "rules.py").write_text(
            textwrap.dedent(
                """
                class Rules:
                    def validate(self, component, context):
                        return ()

                def get_rules():
                    return Rules()
                """
            ),
            encoding="utf-8",
        )
        registry.reload()
        assert registry.issues_for(project.component("db"), context_for(project)) == ()


class TestTemplateProviderPort:
    def test_a_declared_template_is_read(self, tmp_path: Path) -> None:
        plugin = _write_plugin(
            tmp_path,
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "templates:\n  docker-compose: templates/compose.yml.j2\n",
        )
        (plugin / "templates").mkdir()
        (plugin / "templates" / "compose.yml.j2").write_text(
            "image: postgres:16\n", encoding="utf-8"
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        assert registry.template_for("pg", "docker-compose") == "image: postgres:16\n"

    def test_an_undeclared_target_returns_none(self, tmp_path: Path) -> None:
        _write_plugin(
            tmp_path, "pg", "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        assert registry.template_for("pg", "docker-compose") is None

    def test_an_unknown_technology_returns_none(self) -> None:
        assert Registry(sources=[]).template_for("nope", "docker-compose") is None

    def test_a_declared_but_missing_template_file_returns_none(self, tmp_path: Path) -> None:
        _write_plugin(
            tmp_path,
            "pg",
            "name: pg\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
            "templates:\n  docker-compose: templates/absent.yml.j2\n",
        )
        registry = Registry(sources=[FilesystemSource([tmp_path], use_defaults=False)])
        assert registry.template_for("pg", "docker-compose") is None

    def test_the_real_postgres_plugin_declares_a_docker_compose_template(self) -> None:
        repo_root = Path(__file__).resolve().parents[3]
        plugins_dir = repo_root / "plugins"
        registry = Registry(sources=[FilesystemSource([plugins_dir], use_defaults=False)])
        source = registry.template_for("postgres", "docker-compose")
        assert source is not None
        assert "image: postgres" in source
