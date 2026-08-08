# Recommendation Engine - API Reference

Importable from `dps.recommendation`.

## `Recommender`

```python
Recommender(
    rules=None,        # Sequence[RecommendationRule] | None
    *,
    catalog=None,       # TechnologyCatalog
    validator=None,     # Validator
)
```

`catalog` defaults to `PermissiveTechnologyCatalog` (knows no technologies), and `validator`
defaults to a plain `Validator` built from that same catalog. Pass the plugin `Registry` as
`catalog`, and a `Validator` also wired to it, so a suggestion is judged by the exact rules the
rest of the system holds the project to.

Passing `rules` explicitly **replaces** the default set.

| Member | |
|---|---|
| `.recommend(project, issues) -> RecommendationReport` | Propose fixes for `issues`, verify each, report. Never raises on account of a rule or a suggestion. |
| `.rules -> tuple[RecommendationRule, ...]` | The rules that will run, in registration order. |

`issues` is typically `Validator(...).validate(project).issues` — the recommender does not
validate the project itself; it is handed what is already known to be wrong.

## `RecommendationReport`

Frozen. Build with `RecommendationReport.of(suggestions, rejected=..., failures=...)`, which sorts
each bucket.

| Member | Returns |
|---|---|
| `.suggestions` | verified safe to apply, sorted by `(rule, id)` |
| `.rejected` | proposed then held back, sorted by `(rule, id)` |
| `.failures` | a rule or a suggestion that raised, sorted like `ValidationReport.issues` |
| `.by_id(suggestion_id)` | the matching accepted suggestion, or `None` |
| `.summary()` | `"2 suggestions, 1 rejected"`, or `"no suggestions"` |
| `len(report)` | count of `.suggestions` |

## `RejectedSuggestion`

| Field | |
|---|---|
| `suggestion` | what was proposed |
| `reason` | why it was held back — the new error(s) applying it would have introduced |

## `Suggestion`

```python
@runtime_checkable
class Suggestion(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def rule(self) -> str: ...
    @property
    def summary(self) -> str: ...
    @property
    def components(self) -> tuple[str, ...]: ...
    def apply(self, project: Project) -> Project: ...
```

Read-only properties, so a frozen dataclass can be a suggestion. `apply` calls exactly one
`Project.with_*` method and returns a new project; the one passed in is unchanged.

### `AddConnection`

```python
AddConnection(id: str, rule: str, summary: str, connection: Connection)
```

`.components` is `(connection.source, connection.target)`. `.apply` calls
`project.with_connection(self.connection)`.

### `UpdateComponentTechnology`

```python
UpdateComponentTechnology(id: str, rule: str, summary: str, component_id: str, technology: str)
```

`.components` is `(self.component_id,)`. `.apply` copies the named component with its
`technology` replaced and calls `project.with_updated_component(...)`.

## `RecommendationRule`

```python
@runtime_checkable
class RecommendationRule(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def description(self) -> str: ...
    def propose(self, context: RecommendationContext) -> Iterable[Suggestion]: ...
```

A rule **returns** suggestions; it never applies one and never decides whether its own suggestion
is safe. An exception escaping `propose` is treated as a defect in the rule and reported as
`recommendation.rule-failed`.

### `RecommendationContext`

From `dps.recommendation.context`. Frozen. Built with `context_for(project, issues=(), catalog=None)`.

| Member | |
|---|---|
| `.project` | the project to propose changes to |
| `.catalog` | the technology catalog |
| `.issues` | what is currently wrong with the project |
| `.graph` | the derived topology, rebuilt on access |
| `.issues_for(rule)` | every issue produced by one validation rule id |

## `default_rules()`

```python
default_rules() -> tuple[RecommendationRule, ...]
```

Assembles the eight default rules: the seven `ConnectExistingCounterpart` instances from
`category_rules()`, plus `SuggestKnownTechnology`. Returns a value you can inspect, subset, or
extend before handing to `Recommender`.

## The rule set

| Rule | Addresses | Proposes |
|---|---|---|
| `recommend.connect-streaming-consumer` | `deps.streaming-without-consumer` | `AddConnection`, `READS_FROM` |
| `recommend.connect-streaming-producer` | `deps.streaming-without-producer` | `AddConnection`, `WRITES_TO` |
| `recommend.connect-warehouse-source` | `deps.warehouse-without-source` | `AddConnection`, `WRITES_TO` |
| `recommend.connect-lakehouse-source` | `deps.lakehouse-without-source` | `AddConnection`, `WRITES_TO` |
| `recommend.connect-visualization-source` | `deps.visualization-without-source` | `AddConnection`, `QUERIES` |
| `recommend.connect-transformation-target` | `deps.transformation-without-target` | `AddConnection`, `WRITES_TO` |
| `recommend.connect-scheduler-target` | `deps.scheduler-orchestrates-nothing` | `AddConnection`, `ORCHESTRATES` |
| `recommend.known-technology` | `technology.unknown` | `UpdateComponentTechnology` |
| `recommendation.rule-failed` | — | a rule raised while proposing |
| `recommendation.suggestion-failed` | — | a suggestion's own `apply()` raised |

## `Advisor`

```python
@runtime_checkable
class Advisor(Protocol):
    def advise(self, context: RecommendationContext) -> Iterable[Suggestion]: ...
```

The M10 seam. Structurally identical to `RecommendationRule.propose` on purpose: an AI advisor is
just another proposer, and its output would go through the same apply-and-revalidate gate as any
rule's. Declared now so the dependency direction is fixed before M10 needs it. Nothing implements
it yet, and `Recommender` does not call one.

## Writing a rule

```python
from dps.recommendation.suggestion import AddConnection


class SuggestBackupTarget:
    id = "recommend.connect-backup-target"
    description = "Wire an existing storage component as a backup target."

    def propose(self, context):
        for issue in context.issues_for("deps.no-backup-target"):
            for component_id in issue.components:
                ...
                yield AddConnection(
                    id=f"{self.id}:{component_id}",
                    rule=self.id,
                    summary="...what this changes, and why",
                    connection=...,
                )
```

Then `Recommender(rules=[*default_rules(), SuggestBackupTarget()])`. A suggested rule never needs
to check whether its own output is safe — the engine verifies every suggestion the same way,
regardless of which rule produced it.
