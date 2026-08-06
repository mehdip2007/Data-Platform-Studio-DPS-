# Validation Engine - Known Limitations

What the engine deliberately does not do, and what it cannot do yet. Each entry says which, because
the two need different responses.

## By design

### No suppression

A rule you disagree with cannot be turned off. There is no `--ignore-rule`, no `# dps: ignore`, no
per-project configuration.

This will be the first real complaint, and it is deferred on purpose: suppression is
*configuration*, and DPS has nowhere to put configuration yet. Deciding where it lives, and how it
interacts with `--plugin-path` and environment variables, is a decision that deserves making once
rather than being improvised into a flag.

### No auto-fix

Several rules know exactly what the fix is — that is what `remedy` holds. `dps validate --fix` is
tempting and belongs to the recommendation engine (M4), which will own "propose a change to the
model". A validator that edits projects is two subsystems wearing one name.

### Warnings do not fail

Only errors make `is_valid` false and only errors exit non-zero, unless `--warnings-as-errors`.
An architecture mid-design is legitimately incomplete, and an engine that errors on every
unfinished edge is one people learn to route around. Warnings that get read beat errors that get
suppressed.

### The engine names no technologies

There is no `rules/postgres.py`. The charter's example layout has one, and it would put technology
names inside the layer that must not have them (ADR-0001). Technology-specific rules live in the
plugin that owns the technology. The consequence is that a technology with no plugin gets only
structural and category-level checking — which is honest, since DPS genuinely knows nothing else
about it.

### Every connection is a dependency

Inherited from `ProjectGraph`: a `MONITORS` edge counts toward cycles and toward "is this component
wired up" exactly like a `DEPENDS_ON` edge. Prometheus scraping a database does not really mean the
database must start first. Documented in the project-model limitations; if it becomes a real
constraint the fix belongs on `ConnectionRole`, not here.

## Current limits

### Rules cannot see environments

Nothing validates per-environment settings, because per-environment component overrides do not
exist yet. When they land, "this override is invalid in production" becomes possible and this rule
set does not yet have a place for it.

### Plugin rule ids are unnamespaced

`plugins/dbt` uses `dbt.*` by convention and nothing enforces it. Two plugins could collide on a
rule id, and the registry would not notice. Easy to fix by prefixing with the technology; deferred
until more than two plugins exist.

### A plugin cannot contribute a project-level rule

`ComponentRuleProvider` is asked per component. A plugin that wants to say something about the
architecture as a whole — rather than about one of its own components — has no way to. Deferred
deliberately (ADR-0008): it raises ordering and trust questions with no concrete demand yet.

### Every rule walks every component

No indexing. Fine at tens of components, and every realistic project is. If one ever reaches
thousands, rules should be handed a category index rather than scanning the list each.

### The report has no machine-readable form

No `--json`. Nothing consumes it yet, and inventing the shape before there is a consumer usually
means inventing the wrong one. The `Issue` fields were chosen with that serialization in mind.

### Schema-derived messages are only as good as `jsonschema`

`settings.schema` issues carry the message the JSON Schema validator produced. For a type or range
failure that reads well — "999 is greater than the maximum of 64". For `not` it reads
"should not be valid under {...}", which fails the charter's standard outright.

That is a real limitation, and the guidance that falls out of it is in
[`plugins/dbt/`](../../plugins/dbt/): if a schema construct cannot explain itself, move the rule
into the plugin's capability module. `plugins/dbt` has one rule of each kind for exactly this
reason.

## Not defects

- **No recommendations.** M4.
- **No generated artifacts.** M5.
- **The committed example reports nine errors.** All of them `technology.unknown`, because DPS has
  two plugins and the example uses nine technologies. That is the correct answer, and the
  integration suite asserts it rather than hiding it.
