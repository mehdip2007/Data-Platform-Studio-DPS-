"""Tests for engine creation and where the database URL comes from."""

from __future__ import annotations

import pytest

from dps.backend import DATABASE_URL_ENV, create_engine, database_url


class TestDatabaseUrl:
    def test_reads_the_environment(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv(DATABASE_URL_ENV, "postgresql+asyncpg://localhost/dps")
        assert database_url() == "postgresql+asyncpg://localhost/dps"

    def test_an_unset_variable_is_none_not_an_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Every command that does not touch the database works without one configured."""
        monkeypatch.delenv(DATABASE_URL_ENV, raising=False)
        assert database_url() is None

    def test_an_empty_variable_is_none_too(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """An exported-but-empty variable is a misconfiguration, not a URL."""
        monkeypatch.setenv(DATABASE_URL_ENV, "")
        assert database_url() is None


class TestCreateEngine:
    def test_builds_an_engine_for_an_async_url(self) -> None:
        engine = create_engine("postgresql+asyncpg://localhost/dps")
        assert engine.url.database == "dps"
        assert engine.url.drivername == "postgresql+asyncpg"

    def test_refuses_a_synchronous_url_rather_than_failing_later(self) -> None:
        """The blocking driver would fail at first use, with an error that does not say why."""
        with pytest.raises(ValueError, match="names no async driver") as caught:
            create_engine("postgresql://localhost/dps")
        assert "postgresql+asyncpg" in str(caught.value)

    def test_the_refusal_explains_what_would_have_gone_wrong(self) -> None:
        with pytest.raises(ValueError, match="blocking driver") as caught:
            create_engine("postgresql://localhost/dps")
        assert "ADR-0012" in str(caught.value)
