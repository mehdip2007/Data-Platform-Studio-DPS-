"""The engine: run every rule over a project and collect what they find.

Deliberately dull. All the interesting behaviour is in the rules; the engine's only jobs are to
assemble them, build the context, and make sure one bad rule cannot take down the run.

That last part is why this is not a one-line ``chain.from_iterable``. A rule that raises is a bug
in the rule, and the honest response is to report *that* as an issue and carry on - the same
posture the plugin registry takes toward a plugin whose rules explode. An engine that dies on the
first buggy rule tells the user nothing about the other twenty.

A rule that needs a port takes it in its constructor rather than fishing it out of the context.
The context carries what *every* rule may look at; a dependency only two rules have belongs in
those two rules, where it is visible and can be faked in a test.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from dps.core.issues import Issue, Severity
from dps.core.ports.component_rules import RuleContext
from dps.core.ports.technology_catalog import PermissiveTechnologyCatalog
from dps.validation.report import ValidationReport
from dps.validation.rules import default_rules

if TYPE_CHECKING:
    from collections.abc import Sequence

    from dps.core.model.project import Project
    from dps.core.ports.component_rules import ComponentRuleProvider
    from dps.core.ports.settings_schema import SettingsSchemaResolver
    from dps.core.ports.technology_catalog import TechnologyCatalog
    from dps.validation.rule import Rule

__all__ = ["Validator"]


class Validator:
    """Runs a set of rules over a project.

    Every port defaults to its permissive implementation, so the engine works with no plugins
    wired in - it just has less to say. The CLI passes the real plugin registry, which satisfies
    all three ports at once.

    Args:
        rules: The rules to run. When ``None``, the default set is assembled with the ports below
            injected into the two rules that need them.
        catalog: Answers what layer a technology sits in.
        settings: Validates component settings against their plugin's schema.
        component_rules: Supplies plugin-contributed rules.
    """

    def __init__(
        self,
        rules: Sequence[Rule] | None = None,
        *,
        catalog: TechnologyCatalog | None = None,
        settings: SettingsSchemaResolver | None = None,
        component_rules: ComponentRuleProvider | None = None,
    ) -> None:
        self._catalog = catalog or PermissiveTechnologyCatalog()
        self._rules: tuple[Rule, ...] = (
            default_rules(settings=settings, component_rules=component_rules)
            if rules is None
            else tuple(rules)
        )

    @property
    def rules(self) -> tuple[Rule, ...]:
        """The rules this validator will run, in registration order."""
        return self._rules

    def validate(self, project: Project) -> ValidationReport:
        """Run every rule over a project.

        Args:
            project: The project to check. It is already *structurally* valid - the model
                guarantees no duplicate ids, no dangling connections - so every rule here is about
                whether the architecture makes sense.

        Returns:
            A report, sorted deterministically. Never raises on account of a rule.
        """
        context = RuleContext(project=project, catalog=self._catalog)
        found: list[Issue] = []
        for rule in self._rules:
            found.extend(_run(rule, context))
        return ValidationReport.of(found)


def _run(rule: Rule, context: RuleContext) -> tuple[Issue, ...]:
    """Run one rule, converting a crash into a reportable issue."""
    try:
        return tuple(rule.check(context))
    except Exception as exc:
        rule_id = getattr(rule, "id", type(rule).__name__)
        return (
            Issue(
                rule="engine.rule-failed",
                message=(
                    f"rule {rule_id!r} raised {type(exc).__name__}: {exc}, so whatever it checks "
                    f"has not been checked"
                ),
                severity=Severity.ERROR,
                remedy="This is a defect in the rule, not in the project. Please report it.",
            ),
        )
