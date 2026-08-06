# ADR-0008: The validation engine

## Status

Accepted (2026-08-06, M3).

## Context

The Canonical Project Model guarantees a project is *structurally* valid: no duplicate ids, no
dangling connections, no self-edges (ADR-0003). It says nothing about whether the architecture
makes sense. A project with Kafka that nothing reads from, a warehouse with no data flowing in, two
components fighting over host port 8080, or a component naming a technology no plugin provides -
all of those load, serialize and round-trip perfectly today.

The charter is specific about the standard: **the validator must explain WHY something is
invalid**, not merely that it is. That obligation, more than any other requirement, shapes the
decisions below.

Four questions had to be answered.

1. **Where does the engine live, and how does it reach the plugin world?**
2. **What is a rule, and how are rules organised?**
3. **What vocabulary do findings use?**
4. **Which rules are technology-specific, and which only look that way?**

## Decision

### The engine is its own package, depending on `dps-core` only

`dps-validation` implements the package topology already fixed by
[ADR-0006](ADR-0006-plugin-model.md). It does **not** import `dps-plugin-sdk`. Settings schemas and
plugin-contributed rules arrive through `SettingsSchemaResolver`, `TechnologyCatalog` and
`ComponentRuleProvider` - ports the core declares and the registry implements. `dps-cli` wires the
registry in; it satisfies all three.

This is what makes those ports load-bearing rather than ceremonial. Had the engine lived inside
core, or been allowed to import the SDK, they would exist for nothing.

### A rule is a small object; rules are grouped by concern

```python
@runtime_checkable
class Rule(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def description(self) -> str: ...
    def check(self, context: RuleContext) -> Iterable[Issue]: ...
```

`id` and `description` are read-only properties rather than plain attributes so that a frozen
dataclass can be a rule - `MissingCounterpart` is one.

Rules live in `rules/graph.py`, `rules/dependencies.py`, `rules/ports.py`, `rules/technology.py`
and `rules/settings.py`. That is the charter's shape **minus** its `validators/postgres.py`,
`kafka.py` and `spark.py`. Those would put technology names inside the engine, which
[ADR-0001](ADR-0001-clean-architecture.md) forbids and which would make "add a technology" mean
"edit the validator". Technology-specific rules belong to the plugin that owns the technology and
reach the engine through `ComponentRuleProvider`. **This is a deliberate deviation from the charter
and is recorded here.**

A rule that needs a port takes it in its constructor. The context carries what *every* rule may
look at; a dependency that two rules have belongs in those two rules, where it is visible and can
be faked in a test.

### One `Issue` vocabulary, in the core

`SettingsIssue` folds into `dps.core.issues.Issue`, carrying `rule`, `message`, `severity`,
`remedy`, `components` and `path`. One type for "something is wrong with this project", shared by
the settings port, the engine, plugin rules, the CLI and later the API and UI.

Three of those fields exist because of the charter's standard:

- `message` says what is wrong **and why it matters**, not what was expected.
- `remedy` is a separate field, not more prose, because a UI renders it differently and a terse
  mode drops it.
- `rule` is a stable id, so an issue can be filtered, counted, linked to documentation and
  eventually suppressed without matching on prose.

`Severity` defaults to `ERROR`, making severity an opt-*down*: a rule author who has not thought
about it produces the loud answer, not the quiet one.

### Severity policy

**Errors** mean DPS cannot honestly generate a working platform: cycles, host-port conflicts,
unknown technologies, invalid settings. This is the line `dps validate` exits non-zero on.

**Warnings** mean probably-wrong or incomplete. Every category-level dependency rule is a warning,
because an architecture mid-design is legitimately unfinished and an engine that errors on every
missing edge is one people learn to route around.

### Most "technology" rules are category rules

The charter's headline example, "Kafka without consumers", is not about Kafka. It is *a streaming
component with no inbound `READS_FROM` edge* - equally true of Kinesis and Pulsar. Same for
"warehouse without storage" and "Superset without a SQL endpoint".

Keyed on `StackCategory`, these live in the engine and work before any plugin exists. That is most
of what makes the engine useful in a repository with two plugins.

### Failure isolation

A rule that raises produces an `engine.rule-failed` issue and the run continues - the same posture
the plugin registry takes toward a plugin whose rules explode. An engine that dies on the first
buggy rule tells the user nothing about the other twenty. The engine materialises each rule's
output inside its `try`, because a generator that raises lazily would otherwise escape.

### Deterministic reports

`ValidationReport` sorts by severity, then rule, then components, then path. Reports are rendered,
diffed and asserted on; an order that depends on which rule ran first makes every downstream
comparison unstable for no reason. Same discipline the project codec applies to its output
([ADR-0004](ADR-0004-serialization-and-schema-versioning.md)).

## Alternatives considered

**Validation inside `dps-core`.** Fewer packages, and the model could validate itself on
construction. Rejected: the engine needs plugin knowledge, so core would need to reach outward, and
the three ports would become decoration. It would also make every `with_*` derivation pay for full
validation, when the point of cheap derivation is speculative editing.

**Rules as plain functions with a decorator registry.** Lighter, and very testable. Rejected
because a rule needs metadata - a stable id and a description the CLI can list - and hanging
attributes on functions is a worse way to carry it than a small class. Import-time registration
also makes the active rule set implicit, where `default_rules()` makes it a value you can inspect,
subset and pass to `Validator`.

**Two issue types, `SettingsIssue` and `ValidationIssue`, with an adapter.** No churn on the M2
API. Rejected: two near-identical types plus a conversion at the seam, and every consumer -
CLI, API, UI - would have to learn both. Nothing is published to PyPI, so the churn is free now
and never again.

**Errors for the category rules.** Stricter, and arguably more honest about an incomplete
architecture. Rejected: `dps validate` would fail on every project until the last edge is drawn,
which trains users to pass `--ignore` and stop reading. Warnings that are read beat errors that
are suppressed.

**Letting plugins register engine-level rules** (a plugin contributing a rule about the *project*
rather than about its own components). Rejected for M3: it raises ordering and trust questions -
which plugin's project-level rule runs first, and what happens when two disagree - with no
concrete demand yet. The component-scoped seam plus category rules covers every example in the
charter.

## Consequences

- The engine is useful with no plugins installed. Structure, ports and category rules all work on
  any project.
- Adding a rule is adding a small class to one module and one line to `default_rules()`. Each is
  independently testable, which is why the rule set has per-rule tests rather than one big
  integration assertion.
- Every issue must carry a remedy and an explanation. That is enforced by the integration test over
  the committed example, which asserts every issue explains itself.
- There is no suppression mechanism. A rule a user disagrees with cannot yet be turned off, which
  will become the first real complaint. Deliberately deferred: suppression is configuration, and
  configuration needs a decision about where it lives and how it interacts with `--plugin-path`.
- The `Issue` fold is a breaking change to the M2 API surface. Acceptable only because nothing is
  published; it would not be later.

## Future considerations

- **Rule suppression**, per project and per component. Needs a home for configuration first.
- **Auto-fix.** Several rules know exactly what the fix is. `dps validate --fix` is tempting and
  should wait for the recommendation engine (M4), which will own "propose a change to the model".
- **Severity overrides**, so a team can promote a warning to an error in CI. Same configuration
  question as suppression.
- **Rules over environments.** Nothing currently validates per-environment settings, because
  per-environment overrides do not exist yet (see the project-model future work).
- **Performance.** Every rule walks every component. Fine at tens of components; if a project ever
  reaches thousands, rules should be indexed by category rather than each scanning the list.
- **Project-level plugin rules**, if a concrete need appears.
