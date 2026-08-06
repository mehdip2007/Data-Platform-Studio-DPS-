"""Tests for loading a plugin's capability module.

Every failure mode gets a test, because the whole value of this module is telling an author which
of the several things went wrong. A generic message would be no better than the `AttributeError`
at call time that it exists to replace.
"""

from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import pytest

from dps.core.issues import Issue, Severity
from dps.core.model import Component, Project, StackCategory
from dps.core.ports import context_for
from dps.plugin_sdk.capability import load_plugin_rules
from dps.plugin_sdk.errors import CapabilityModuleError, InvalidManifestError
from dps.plugin_sdk.manifest import load_manifest
from dps.plugin_sdk.rules import PluginRules

WORKING_RULES = """
    from dps.core.issues import Issue, Severity

    class Rules:
        def validate(self, component, context):
            return (
                Issue(
                    rule="fake.always",
                    message="a rule ran",
                    severity=Severity.WARNING,
                ),
            )

    def get_rules():
        return Rules()
"""


def write_plugin(
    root: Path,
    name: str = "fake",
    *,
    python_module: str | None = "rules",
    module_body: str | None = WORKING_RULES,
    module_filename: str | None = None,
) -> Path:
    """Create a plugin directory, optionally with a capability module."""
    plugin_dir = root / name
    plugin_dir.mkdir(parents=True, exist_ok=True)
    manifest = f"name: {name}\nversion: '1'\nmanifest_version: 1\ncategory: storage\n"
    if python_module is not None:
        manifest += f"python_module: {python_module}\n"
    (plugin_dir / "plugin.yaml").write_text(manifest, encoding="utf-8")
    if module_body is not None:
        filename = module_filename or f"{python_module}.py"
        target = plugin_dir / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(textwrap.dedent(module_body), encoding="utf-8")
    return plugin_dir


class TestLoadingSucceeds:
    def test_module_next_to_the_manifest(self, tmp_path: Path) -> None:
        """The case that matters: a plugin is a directory, and its code lives in it."""
        rules = load_plugin_rules(load_manifest(write_plugin(tmp_path)))
        assert rules is not None
        assert isinstance(rules, PluginRules)

    def test_the_rules_actually_run(self, tmp_path: Path) -> None:
        rules = load_plugin_rules(load_manifest(write_plugin(tmp_path)))
        assert rules is not None
        project = Project(name="demo").with_component(
            Component(id="db", technology="fake", category=StackCategory.STORAGE)
        )
        issues = rules.validate(project.component("db"), context_for(project))
        assert len(issues) == 1
        assert issues[0].severity is Severity.WARNING

    def test_a_package_directory_works_too(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(
            tmp_path, python_module="rules", module_filename="rules/__init__.py"
        )
        assert load_plugin_rules(load_manifest(plugin_dir)) is not None

    def test_no_python_module_means_no_rules(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(tmp_path, python_module=None, module_body=None)
        assert load_plugin_rules(load_manifest(plugin_dir)) is None

    def test_two_plugins_may_each_ship_a_module_called_rules(self, tmp_path: Path) -> None:
        """Namespacing in sys.modules, so one plugin's `rules` cannot shadow another's."""
        first = load_plugin_rules(load_manifest(write_plugin(tmp_path / "a", name="alpha")))
        second = load_plugin_rules(load_manifest(write_plugin(tmp_path / "b", name="beta")))
        assert first is not None
        assert second is not None
        assert type(first) is not type(second)

    def test_falls_back_to_an_installed_module(self, tmp_path: Path) -> None:
        """A plugin keeping its rules inside an installed package still works."""
        site = tmp_path / "site"
        (site / "installed_rules_pkg").mkdir(parents=True)
        (site / "installed_rules_pkg" / "__init__.py").write_text(
            textwrap.dedent(WORKING_RULES), encoding="utf-8"
        )
        sys.path.insert(0, str(site))
        try:
            plugin_dir = write_plugin(
                tmp_path, python_module="installed_rules_pkg", module_body=None
            )
            assert load_plugin_rules(load_manifest(plugin_dir)) is not None
        finally:
            sys.path.remove(str(site))
            sys.modules.pop("installed_rules_pkg", None)


class TestEveryFailureModeIsDiagnosed:
    def test_module_is_nowhere_to_be_found(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(tmp_path, python_module="absent", module_body=None)
        with pytest.raises(CapabilityModuleError) as caught:
            load_plugin_rules(load_manifest(plugin_dir))
        assert "looked for absent.py" in caught.value.reason
        assert caught.value.plugin_name == "fake"
        assert caught.value.python_module == "absent"

    def test_module_raises_on_import(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(tmp_path, module_body="raise RuntimeError('boom')\n")
        with pytest.raises(CapabilityModuleError, match=r"importing rules\.py raised RuntimeError"):
            load_plugin_rules(load_manifest(plugin_dir))

    def test_module_defines_no_factory(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(tmp_path, module_body="VALUE = 1\n")
        with pytest.raises(CapabilityModuleError, match="defines no get_rules"):
            load_plugin_rules(load_manifest(plugin_dir))

    def test_factory_is_not_callable(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(tmp_path, module_body="get_rules = 42\n")
        with pytest.raises(CapabilityModuleError, match="get_rules is a int, not a function"):
            load_plugin_rules(load_manifest(plugin_dir))

    def test_factory_raises(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(
            tmp_path, module_body="def get_rules():\n    raise ValueError('nope')\n"
        )
        with pytest.raises(CapabilityModuleError, match=r"get_rules\(\) raised ValueError: nope"):
            load_plugin_rules(load_manifest(plugin_dir))

    def test_factory_returns_something_without_validate(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(tmp_path, module_body="def get_rules():\n    return object()\n")
        with pytest.raises(CapabilityModuleError) as caught:
            load_plugin_rules(load_manifest(plugin_dir))
        assert "does not implement PluginRules" in caught.value.reason
        assert "no `validate` method" in caught.value.reason
        assert "validate(self, component, context)" in caught.value.reason

    def test_factory_returns_something_whose_validate_is_not_callable(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(
            tmp_path,
            module_body="class Bad:\n    validate = 1\n\ndef get_rules():\n    return Bad()\n",
        )
        with pytest.raises(CapabilityModuleError, match="not a method"):
            load_plugin_rules(load_manifest(plugin_dir))

    def test_a_failed_import_does_not_leave_a_broken_module_behind(self, tmp_path: Path) -> None:
        """A half-executed module in sys.modules would poison the next attempt."""
        plugin_dir = write_plugin(tmp_path, module_body="raise RuntimeError('boom')\n")
        with pytest.raises(CapabilityModuleError):
            load_plugin_rules(load_manifest(plugin_dir))
        assert not [key for key in sys.modules if key.startswith("dps_plugin_capability.fake")]

    def test_the_error_names_the_plugin_and_the_module(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(tmp_path, name="postgres", module_body="VALUE = 1\n")
        with pytest.raises(CapabilityModuleError) as caught:
            load_plugin_rules(load_manifest(plugin_dir))
        message = str(caught.value)
        assert "'postgres'" in message
        assert "'rules'" in message


class TestModuleNameIsValidated:
    """`python_module` names a module, so anything path-shaped is refused as nonsense."""

    @pytest.mark.parametrize("name", ["../evil", "/etc/passwd", "a-b", "1rules", "..", "a..b"])
    def test_a_path_shaped_module_name_is_a_manifest_error(self, tmp_path: Path, name: str) -> None:
        plugin_dir = write_plugin(tmp_path, python_module=name, module_body=None)
        with pytest.raises(InvalidManifestError, match="dotted Python module name"):
            load_manifest(plugin_dir)

    def test_writing_the_filename_is_diagnosed(self, tmp_path: Path) -> None:
        """`python_module: rules.py` is a valid dotted name meaning rules/py.py - say so."""
        plugin_dir = write_plugin(tmp_path, python_module="rules.py", module_body=None)
        with pytest.raises(CapabilityModuleError) as caught:
            load_plugin_rules(load_manifest(plugin_dir))
        assert "rules/py.py" in caught.value.reason
        assert "`python_module: rules`" in caught.value.reason

    def test_a_dotted_name_is_accepted(self, tmp_path: Path) -> None:
        plugin_dir = write_plugin(
            tmp_path, python_module="pkg.rules", module_filename="pkg/rules.py"
        )
        assert load_plugin_rules(load_manifest(plugin_dir)) is not None


class TestProtocolSurface:
    def test_a_conforming_class_satisfies_PluginRules(self) -> None:  # noqa: N802
        class Rules:
            def validate(self, component: Component, context: object) -> tuple[Issue, ...]:  # noqa: ARG002
                return ()

        assert isinstance(Rules(), PluginRules)

    def test_a_class_without_validate_does_not(self) -> None:
        class NotRules:
            pass

        assert not isinstance(NotRules(), PluginRules)
