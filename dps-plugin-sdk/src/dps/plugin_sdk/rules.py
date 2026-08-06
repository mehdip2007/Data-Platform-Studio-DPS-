"""The capability-module contract: how a plugin contributes its own validation rules.

A plugin may declare ``python_module: rules`` in its manifest. The named module is loaded only when
validation actually runs, and must expose one factory:

.. code-block:: python

    # rules.py, next to plugin.yaml
    from dps.core.issues import Issue, Severity


    class DbtRules:
        def validate(self, component, context):
            ...
            return ()


    def get_rules():
        return DbtRules()

A factory rather than a module-level instance, so construction is lazy and the SDK can pass
context in a later version without breaking the signature authors code against today.

The escape hatch is expected to be **rare**. JSON Schema's ``if``/``then`` handles more than people
expect - ``plugins/postgres`` expresses "logical replication requires a replication slot"
declaratively, with no Python at all. Reach for a capability module when a rule needs to know what
the technology *means*, or what its neighbours are.

See ADR-0009 for the contract, and :mod:`dps.plugin_sdk.capability` for how the module is found.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, runtime_checkable

if TYPE_CHECKING:
    from dps.core.issues import Issue
    from dps.core.model.component import Component
    from dps.core.ports.component_rules import RuleContext

__all__ = ["RULES_FACTORY", "PluginRules"]


@runtime_checkable
class PluginRules(Protocol):
    """Validation rules a plugin's capability module contributes.

    Validation only. Lifecycle hooks (``on_load``, ``before_generate``, ``after_generate``) are
    deliberately excluded (ADR-0006): designing them before the artifact generator exists would
    mean M5 inheriting a wrong abstraction, or breaking every plugin in its first release.
    """

    def validate(self, component: Component, context: RuleContext) -> tuple[Issue, ...]:
        """Return this plugin's issues for one of its components.

        Args:
            component: The component whose technology this plugin owns. Its ``settings`` have
                already been checked against the plugin's JSON Schema, so this method is for what
                the schema cannot express.
            context: What the rule may look at - the whole project, its graph, and the technology
                catalog. Present so a plugin can reason about its neighbours, which a
                component-only signature would have made impossible (ADR-0009).

        Returns:
            Every issue found. An empty tuple means the plugin is satisfied. Issues need not name
            the component; the registry attributes them with :meth:`Issue.located`.

        Raising is not the way to report a problem - return an issue. An exception escaping here is
        treated as a defect *in the plugin*, reported as such, and does not stop validation of the
        rest of the project.
        """
        ...


#: The attribute name a capability module must define.
#:
#: Deliberately a name, not a stub implementation: the function belongs in the *plugin's* module,
#: and shipping a raising ``get_rules`` here would be a fake that authors could import by mistake.
#: :mod:`dps.plugin_sdk.capability` does ``getattr(module, RULES_FACTORY)`` and checks the result
#: against :class:`PluginRules`.
RULES_FACTORY = "get_rules"
