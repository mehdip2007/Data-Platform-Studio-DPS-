"""Validation rules contributed by the dbt plugin.

The reference capability module. It exists to demonstrate the one thing a plugin cannot say any
other way: a rule about the component's *neighbours*.

There are two reasons to be here, and this module has one of each:

* ``dbt.ambiguous-target`` needs the component's **neighbours**, which a settings schema cannot
  see at all.
* ``dbt.full-refresh-with-incremental`` is expressible in JSON Schema - and was, as an
  ``if``/``then``/``not`` - but the message it produced read "should not be valid under
  {'properties': {'full_refresh': {'const': True}}}". DPS's standard is that a validator explains
  *why*, and that does not. JSON Schema checks well; it does not always explain well.

Everything the schema *can* explain clearly stays in ``schemas/settings.json`` - types, ranges,
enums, patterns.

Fully typed, because this is the file plugin authors will copy. See ADR-0009 for the contract and
docs/plugin-sdk/api.md for the full surface.
"""

from __future__ import annotations

from collections.abc import Iterator

from dps.core.issues import Issue, Severity
from dps.core.model.component import Component
from dps.core.model.enums import ConnectionRole, StackCategory
from dps.core.ports.component_rules import RuleContext

#: The layers a dbt project can materialise models into.
_TARGET_CATEGORIES = frozenset({StackCategory.WAREHOUSE, StackCategory.LAKEHOUSE})

#: One target is the whole point; two is what makes it ambiguous.
_AMBIGUOUS_FROM = 2


class DbtRules:
    """Rules that depend on how a dbt component is wired into the rest of the platform."""

    def validate(self, component: Component, context: RuleContext) -> tuple[Issue, ...]:
        """Return this plugin's issues for one dbt component.

        Args:
            component: The dbt component. Its settings have already been checked against
                ``schemas/settings.json``, so this is only for what the schema cannot express.
            context: The project, its graph, and the technology catalog.

        Returns:
            Every issue found.
        """
        return (
            *self._ambiguous_target(component, context),
            *self._full_refresh_with_incremental(component),
        )

    @staticmethod
    def _ambiguous_target(component: Component, context: RuleContext) -> Iterator[Issue]:
        """Report a dbt component that writes into more than one warehouse or lakehouse."""
        targets = sorted(
            connection.target
            for connection in context.project.connections_from(component.id)
            if connection.role is ConnectionRole.WRITES_TO
            and context.project.component(connection.target).category in _TARGET_CATEGORIES
        )
        if len(targets) < _AMBIGUOUS_FROM:
            return

        yield Issue(
            rule="dbt.ambiguous-target",
            message=(
                f"{component.id!r} writes to {len(targets)} warehouses or lakehouses "
                f"({', '.join(targets)}), but a dbt project builds against exactly one target at "
                f"a time, so there is no way to tell which of these its models should "
                f"materialise into"
            ),
            severity=Severity.ERROR,
            remedy=(
                "Keep one writes-to connection and remove the others, or split this into one dbt "
                "component per target, each with its own profiles.yml target."
            ),
            components=(component.id, *targets),
        )

    @staticmethod
    def _full_refresh_with_incremental(component: Component) -> Iterator[Issue]:
        """Report the contradiction between an incremental default and always rebuilding."""
        settings = component.settings
        if settings.get("materialization") != "incremental" or not settings.get("full_refresh"):
            return
        yield Issue(
            rule="dbt.full-refresh-with-incremental",
            message=(
                f"{component.id!r} defaults its models to 'incremental' but also sets "
                f"full_refresh, which rebuilds every model from scratch on every run - so the "
                f"models are incremental in name only, and every run costs a full rebuild"
            ),
            severity=Severity.WARNING,
            remedy=(
                "Drop full_refresh from the component settings and pass --full-refresh on the "
                "runs that actually need it, or change materialization to 'table' if a full "
                "rebuild each time is intended."
            ),
            components=(component.id,),
        )


def get_rules() -> DbtRules:
    """Factory the SDK calls to obtain this plugin's rules."""
    return DbtRules()
