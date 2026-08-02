"""Tests for identifier types and deep immutability."""

from __future__ import annotations

import copy
import math
import re
from typing import Any

import pytest

from dps.core.model.primitives import (
    SECRET_KEY_PATTERN,
    SLUG_PATTERN,
    ImmutableMapping,
    check_text,
    freeze,
    freeze_mapping,
    thaw,
)


class TestSlugPattern:
    @pytest.mark.parametrize(
        "value",
        ["a", "postgres", "kafka-broker", "s3-bucket-01", "x" * 63],
    )
    def test_accepts_valid_slugs(self, value: str) -> None:
        assert re.match(SLUG_PATTERN, value)

    @pytest.mark.parametrize(
        ("value", "why"),
        [
            ("", "empty"),
            ("1postgres", "starts with a digit"),
            ("Postgres", "uppercase"),
            ("post_gres", "underscore is not a DNS label character"),
            ("postgres ", "trailing space"),
            ("-postgres", "starts with a hyphen"),
            ("x" * 64, "one character over the limit"),
        ],
    )
    def test_rejects_invalid_slugs(self, value: str, why: str) -> None:
        assert re.match(SLUG_PATTERN, value) is None, why

    def test_secret_keys_are_environment_variable_shaped(self) -> None:
        assert re.match(SECRET_KEY_PATTERN, "POSTGRES_PASSWORD")
        assert re.match(SECRET_KEY_PATTERN, "postgres_password") is None
        assert re.match(SECRET_KEY_PATTERN, "1_PASSWORD") is None


class TestImmutableMapping:
    def test_behaves_as_a_mapping(self) -> None:
        mapping: ImmutableMapping[str, int] = ImmutableMapping({"a": 1, "b": 2})
        assert mapping["a"] == 1
        assert len(mapping) == 2
        assert sorted(mapping) == ["a", "b"]
        assert "a" in mapping
        assert mapping.get("missing") is None

    def test_has_no_mutating_api(self) -> None:
        mapping: ImmutableMapping[str, int] = ImmutableMapping({"a": 1})
        for attribute in ("__setitem__", "__delitem__", "update", "pop", "clear"):
            assert not hasattr(mapping, attribute), attribute

    def test_equality_against_plain_dicts_and_other_types(self) -> None:
        mapping: ImmutableMapping[str, int] = ImmutableMapping({"a": 1})
        assert mapping == {"a": 1}
        assert mapping == ImmutableMapping({"a": 1})
        assert mapping != {"a": 2}
        assert mapping != "not a mapping"

    def test_is_hashable_so_enclosing_models_stay_value_objects(self) -> None:
        first = ImmutableMapping({"a": 1, "nested": ImmutableMapping({"b": (1, 2)})})
        second = ImmutableMapping({"nested": ImmutableMapping({"b": (1, 2)}), "a": 1})
        assert hash(first) == hash(second)
        assert len({first, second}) == 1

    def test_hash_is_cached_and_stable(self) -> None:
        mapping: ImmutableMapping[str, int] = ImmutableMapping({"a": 1})
        assert hash(mapping) == hash(mapping)

    def test_copies_return_the_same_object(self) -> None:
        mapping: ImmutableMapping[str, int] = ImmutableMapping({"a": 1})
        assert copy.copy(mapping) is mapping
        assert copy.deepcopy(mapping) is mapping

    def test_empty_construction(self) -> None:
        assert len(ImmutableMapping()) == 0
        assert ImmutableMapping(None) == {}

    def test_constructs_from_pairs(self) -> None:
        assert ImmutableMapping([("a", 1)]) == {"a": 1}

    def test_repr_names_the_type(self) -> None:
        assert repr(ImmutableMapping({"a": 1})) == "ImmutableMapping({'a': 1})"


class TestFreeze:
    def test_converts_containers_recursively(self) -> None:
        frozen = freeze({"list": [1, {"deep": True}], "scalar": "x"})
        assert isinstance(frozen, ImmutableMapping)
        assert frozen["list"] == (1, ImmutableMapping({"deep": True}))
        assert isinstance(frozen["list"], tuple)

    @pytest.mark.parametrize("value", [None, True, False, 0, -1, 1.5, "", "text"])
    def test_passes_scalars_through(self, value: Any) -> None:
        assert freeze(value) == value

    def test_returns_already_frozen_mappings_unchanged(self) -> None:
        mapping: ImmutableMapping[str, int] = ImmutableMapping({"a": 1})
        assert freeze(mapping) is mapping
        assert freeze_mapping(mapping) is mapping

    def test_rejects_non_json_types(self) -> None:
        with pytest.raises(ValueError, match="not JSON-compatible"):
            freeze({1, 2})

    def test_rejects_non_json_types_nested(self) -> None:
        with pytest.raises(ValueError, match="not JSON-compatible"):
            freeze({"a": [object()]})

    @pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
    def test_rejects_non_finite_floats(self, value: float) -> None:
        with pytest.raises(ValueError, match="Non-finite float"):
            freeze(value)

    def test_rejects_non_string_keys(self) -> None:
        with pytest.raises(ValueError, match="is not a string"):
            freeze_mapping({1: "a"})

    def test_rejects_non_mappings(self) -> None:
        with pytest.raises(ValueError, match="Expected a mapping"):
            freeze_mapping([1, 2])

    def test_none_becomes_an_empty_mapping(self) -> None:
        assert freeze_mapping(None) == {}


class TestUnrepresentableText:
    """A project file must be able to carry anything the model accepts."""

    @pytest.mark.parametrize(
        "value", ["plain", "with\ttab", "two\nlines", "unicode: café 中文", ""]
    )
    def test_accepts_ordinary_text(self, value: str) -> None:
        assert check_text(value) == value

    @pytest.mark.parametrize(
        ("value", "why"),
        [
            ("\x00", "NUL"),
            ("\x0b", "vertical tab"),
            ("\r", "CR, which YAML rewrites as LF"),
            ("\x1b", "escape"),
            ("\x7f", "DEL, which the YAML reader rejects"),
            ("\x85", "NEL, which YAML treats as a line break"),
            ("\u2028", "line separator"),
            ("\u2029", "paragraph separator"),
        ],
    )
    def test_rejects_characters_yaml_cannot_carry(self, value: str, why: str) -> None:
        with pytest.raises(ValueError, match="cannot represent"):
            check_text(f"prefix{value}suffix")
        assert why

    def test_error_names_the_invisible_code_point(self) -> None:
        with pytest.raises(ValueError, match=r"U\+0085"):
            check_text("a\x85b")

    def test_settings_values_are_checked_too(self) -> None:
        with pytest.raises(ValueError, match="cannot represent"):
            freeze({"a": ["ok", "bad\x7f"]})

    def test_settings_keys_are_checked_too(self) -> None:
        with pytest.raises(ValueError, match="cannot represent"):
            freeze_mapping({"bad\x00key": 1})


class TestThaw:
    def test_is_the_inverse_of_freeze(self) -> None:
        original = {"list": [1, {"deep": True}], "scalar": "x", "null": None}
        assert thaw(freeze(original)) == original

    def test_produces_plain_builtins(self) -> None:
        thawed = thaw(freeze({"a": [1, 2]}))
        assert isinstance(thawed, dict)
        assert isinstance(thawed["a"], list)
