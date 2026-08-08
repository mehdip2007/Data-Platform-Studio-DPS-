"""Tests for rendering one plugin's template into a YAML fragment."""

from __future__ import annotations

import pytest
from tests.unit.generation.builders import component

from dps.generation.rendering import RenderError, component_context, render_fragment


class TestComponentContext:
    def test_carries_identity_and_settings(self) -> None:
        c = component("db", technology="postgres", settings={"max_connections": 100})
        context = component_context(c)
        assert context["component"]["id"] == "db"
        assert context["component"]["technology"] == "postgres"
        assert context["component"]["settings"] == {"max_connections": 100}

    def test_version_is_none_when_unset(self) -> None:
        context = component_context(component("db"))
        assert context["component"]["version"] is None


class TestRenderFragment:
    def test_renders_settings_into_the_fragment(self) -> None:
        source = "image: postgres:{{ component.settings.tag }}\n"
        fragment = render_fragment(source, component("db", settings={"tag": "16"}))
        assert fragment == {"image": "postgres:16"}

    def test_a_template_syntax_error_is_a_render_error(self) -> None:
        with pytest.raises(RenderError, match="db"):
            render_fragment("image: {{ unclosed\n", component("db"))

    def test_output_that_is_not_yaml_is_a_render_error(self) -> None:
        with pytest.raises(RenderError, match="valid YAML"):
            render_fragment("image: [unclosed\n", component("db"))

    def test_output_that_is_not_a_mapping_is_a_render_error(self) -> None:
        with pytest.raises(RenderError, match="mapping"):
            render_fragment("- one\n- two\n", component("db"))

    def test_an_empty_template_renders_an_empty_fragment(self) -> None:
        assert render_fragment("", component("db")) == {}
