# Validation Engine - API Reference

Importable from `dps.validation`.

## `Validator`

```python
Validator(
    rules=None,          # Sequence[Rule] | None
    *,
    catalog=None,        # TechnologyCatalog
    settings=None,       # SettingsSchemaResolver
    component_rules=None,  # ComponentRuleProvider
)
```

Every port defaults to its permissive implementation, so the engine runs with no plugins wired in —
it just has less to say. Pass the plugin `Registry` for all three; it satisfies each.

Passing `rules` explicitly **replaces** the default set, and the ports are then only whatever those
rules were constructed with.

| Member | |
|---|---|
| `.validate(project) -> ValidationReport` | Run every rule. Never raises on account of a rule. |
| `.rules -> tuple[Rule, ...]` | The rules that will run, in registration order. |

## `ValidationReport`

Frozen. Build with `ValidationReport.of(issues)`, which sorts.

| Member | Returns |
|---|---|
| `.issues` | every issue, sorted |
| `.is_valid` | no **errors** — warnings and info do not make a project invalid |
| `.errors` / `.warnings` / `.infos` | filtered by severity |
| `.with_severity(severity)` | filtered by any severity |
| `.for_component(id)` | every issue naming that component |
| `.by_component()` | grouped; an issue naming two components appears under both, and project-level issues under `""` |
| `.rules_triggered()` | the distinct rule ids present, sorted |
| `.summary()` | `"2 errors, 1 warning"`, or `"no problems found"` |
| `len(report)` | issue count |

Ordering is `(severity, rule, components, path)` — deterministic, so a report can be diffed
between runs and asserted on.

## `Issue` and `Severity`

Defined in `dps.core.issues` so every layer shares one vocabulary; re-exported here.

| Field | |
|---|---|
| `rule` | stable id, e.g. `graph.cycle` — filter and document against this, not against prose |
| `message` | what is wrong **and why it matters** |
| `severity` | `ERROR` / `WARNING` / `INFO`, defaulting to `ERROR` |
| `remedy` | what to do about it; may be empty |
| `components` | the components concerned; empty for a project-level issue |
| `path` | dotted path into settings, e.g. `buckets.1` |

`.is_error`, `.sort_key`, and `.located(component_id)` — the last attributes an issue to a
component, used where the producer did not know which component it was checking.

`str(issue)` is a one-line summary and deliberately **omits** `remedy`: running it on produces an
unreadable sentence, and the field exists so a consumer can render it separately.

## `Rule`

```python
@runtime_checkable
class Rule(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def description(self) -> str: ...
    def check(self, context: RuleContext) -> Iterable[Issue]: ...
```

Read-only properties, so a frozen dataclass can be a rule.

A rule **returns** issues; it never raises to report one. An exception escaping `check` is treated
as a defect in the rule and reported as `engine.rule-failed`.

### `RuleContext`

From `dps.core.ports.component_rules`. Frozen.

| Member | |
|---|---|
| `.project` | the whole project |
| `.catalog` | the technology catalog |
| `.graph` | the derived topology, rebuilt on access |

## `default_rules()`

```python
default_rules(settings=None, component_rules=None) -> tuple[Rule, ...]
```

Assembles the eleven default rules, injecting the two ports into the two rules that need them.
Returns a value you can inspect, subset, or extend before handing to `Validator`.

## The rule set

| Rule | Severity | Fires when |
|---|---|---|
| `graph.cycle` | error | Components depend on each other in a loop |
| `graph.isolated-component` | warning | A component has no connections either way (2+ components) |
| `deps.streaming-without-consumer` | warning | Nothing `reads-from` a streaming component |
| `deps.streaming-without-producer` | warning | Nothing `writes-to` it |
| `deps.warehouse-without-source` | warning | Nothing `writes-to` a warehouse |
| `deps.lakehouse-without-source` | warning | Nothing `writes-to` a lakehouse |
| `deps.visualization-without-source` | warning | It `queries`/`reads-from` nothing |
| `deps.transformation-without-target` | warning | It `writes-to` nothing |
| `deps.scheduler-orchestrates-nothing` | info | It `orchestrates` nothing |
| `ports.host-conflict` | error | Two components claim one host port and protocol |
| `technology.unknown` | error | No plugin provides `Component.technology` |
| `technology.category-mismatch` | warning | Component's category differs from its plugin's |
| `settings.schema` | error | Settings fail the plugin's JSON Schema |
| `engine.rule-failed` | error | A rule raised — a defect in the rule, not the project |

Plus whatever plugins contribute, under their own ids (`dbt.ambiguous-target`, …).

## Writing a rule

```python
from dps.core.issues import Issue, Severity


class NoOrphanSecrets:
    id = "secrets.orphan"
    description = "Every declared secret should be used by something."

    def check(self, context):
        for component in context.project.components:
            ...
            yield Issue(
                rule=self.id,
                message="...what is wrong, and why it matters",
                severity=Severity.WARNING,
                remedy="...what to do about it",
                components=(component.id,),
            )
```

Then `Validator(rules=[*default_rules(), NoOrphanSecrets()])`.

Rules that belong to a *technology* rather than to DPS go in that technology's plugin instead —
see [the plugin SDK](../plugin-sdk/api.md#capability-modules-reserved-for-m3).
