"""Which secrets a project needs, which are missing, and the ``.env.example`` - never a value."""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.model import Component, Project, SecretRef, StackCategory
from dps.deployment.secrets import (
    RequiredSecret,
    env_example,
    env_file_keys,
    missing_secrets,
    required_secrets,
)

if TYPE_CHECKING:
    from pathlib import Path


def _project() -> Project:
    return (
        Project(name="shop")
        .with_component(
            Component(
                id="db",
                technology="postgres",
                category=StackCategory.STORAGE,
                secrets=(
                    SecretRef(key="DB_PASSWORD", description="superuser password"),
                    SecretRef(key="OPTIONAL_TOKEN", required=False),
                ),
            )
        )
        .with_component(
            Component(
                id="app",
                technology="app",
                category=StackCategory.PROCESSING,
                secrets=(SecretRef(key="DB_PASSWORD"),),
            )
        )
    )


class TestRequiredSecrets:
    def test_lists_every_declaration_in_component_order(self) -> None:
        assert required_secrets(_project()) == (
            RequiredSecret("DB_PASSWORD", "db", "superuser password", required=True),
            RequiredSecret("OPTIONAL_TOKEN", "db", "", required=False),
            RequiredSecret("DB_PASSWORD", "app", "", required=True),
        )

    def test_a_project_without_secrets_needs_none(self) -> None:
        assert required_secrets(Project(name="empty")) == ()


class TestMissingSecrets:
    def test_a_required_key_with_no_value_is_missing_for_each_component(self) -> None:
        missing = missing_secrets(required_secrets(_project()), env={})
        assert [(s.key, s.component_id) for s in missing] == [
            ("DB_PASSWORD", "db"),
            ("DB_PASSWORD", "app"),
        ]

    def test_an_optional_key_is_never_missing(self) -> None:
        missing = missing_secrets(required_secrets(_project()), env={"DB_PASSWORD": "x"})
        assert missing == ()

    def test_an_empty_environment_value_does_not_count(self) -> None:
        missing = missing_secrets(required_secrets(_project()), env={"DB_PASSWORD": ""})
        assert len(missing) == 2

    def test_a_key_in_the_env_file_counts(self) -> None:
        secrets = required_secrets(_project())
        assert missing_secrets(secrets, env={}, file_keys=frozenset({"DB_PASSWORD"})) == ()


class TestEnvFileKeys:
    def test_reads_only_keys_with_a_value(self, tmp_path: Path) -> None:
        env_file = tmp_path / ".env"
        env_file.write_text(
            "# a comment\n"
            "\n"
            "A=1\n"
            "export B=two\n"
            "EMPTY=\n"
            'QUOTED_EMPTY=""\n'
            "C = 'three'\n"
            "not a pair\n",
            encoding="utf-8",
        )
        assert env_file_keys(env_file) == frozenset({"A", "B", "C"})


class TestEnvExample:
    def test_lists_each_key_once_with_empty_values_and_who_uses_it(self) -> None:
        text = env_example(required_secrets(_project()))
        assert text.count("DB_PASSWORD=\n") == 1
        assert "# used by: db, app\n# superuser password\nDB_PASSWORD=\n" in text
        assert "# used by: db, optional\nOPTIONAL_TOKEN=\n" in text

    def test_never_contains_a_value_even_when_one_is_set(self) -> None:
        # env_example takes no environment at all; this pins that it cannot leak one.
        text = env_example(required_secrets(_project()))
        for line in text.splitlines():
            if line and not line.startswith("#"):
                assert line.endswith("=")
