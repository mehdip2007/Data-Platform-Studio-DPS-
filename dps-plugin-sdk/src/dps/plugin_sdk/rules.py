"""The capability-module contract: a reserved Protocol implemented in M3.

A plugin may declare ``python_module: dps_plugin_postgres.rules`` in its manifest, loaded only when
present. The escape hatch is genuinely rare: JSON Schema's ``if/then`` handles more than people
expect (ADR-0006).

The module exposes one factory, :func:`get_rules`, returning a :class:`PluginRules` implementation.
A factory rather than a module-level instance allows lazy construction and lets the SDK pass context
later without breaking every plugin.

M2 RESERVES this contract; M3 (Validation) implements loading. The slot exists in manifest v1 so the
manifest does not need a version bump when M3 lands. Defining the Protocol now means a plugin author
can code against it today, even though DPS does not yet call it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from dps.core.model.component import Component
    from dps.core.ports.settings_schema import SettingsIssue

__all__ = ["RULES_FACTORY", "PluginRules"]


@runtime_checkable
class PluginRules(Protocol):
    """Validation rules a plugin's capability module may contribute.

    The contract is deliberately validation-only for M2/M3 (ADR-0006). Lifecycle hooks
    (``on_load``, ``before_generate``, ``after_generate``) are explicitly excluded: designing them
    now means designing against an imagined generator, and M5 would inherit a wrong abstraction.
    """

    def validate(self, component: Component) -> tuple[SettingsIssue, ...]:
        """Return plugin-specific validation issues for a component.

        Args:
            component: The component whose settings and shape this plugin owns.

        Returns:
            Every issue found. An empty tuple means the component is valid. Issues carry a dotted
            ``path`` so a UI can highlight the offending field, matching the obligation of
            :class:`~dps.core.ports.settings_schema.SettingsIssue`.
        """
        ...


#: The attribute name a capability module must define.
#:
#: The module named by ``python_module`` must expose ``get_rules() -> PluginRules``. A factory
#: rather than a module-level instance, so construction is lazy and the SDK can pass context in a
#: later version without breaking the signature authors code against today.
#:
#: Deliberately a name, not a stub implementation. The function belongs in the *plugin's* module;
#: shipping a raising ``get_rules`` here would be a fake that authors could import by mistake.
#: M3's loader will call ``getattr(module, RULES_FACTORY)`` and check the result against
#: :class:`PluginRules`.
RULES_FACTORY = "get_rules"
