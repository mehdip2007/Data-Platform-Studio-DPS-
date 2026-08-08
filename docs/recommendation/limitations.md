# Recommendation Engine - Known Limitations

What the engine deliberately does not do, and what it cannot do yet.

## By design

### It never invents a new component

Given "a warehouse with no source", the engine wires an *existing* component to it — it will never
decide that the fix is a new Spark job that does not exist in the project yet. Choosing a
technology for a missing layer is a judgement call among several plausible categories, which the
deterministic engine has no basis for making. That choice is left to the AI advisor `advisor.py`'s
port exists for (M10). See ADR-0010's "Alternatives considered" for why this line was drawn here
rather than further out.

### It cannot fix a setting

`settings.schema` issues have no corresponding recommendation rule. "999 is greater than the
maximum of 64" has an obvious fix to a person and none the engine can derive generically — the
valid range is arbitrary per field, per plugin. A plugin-owned "suggest a valid setting" hook is a
plausible future capability module, not something the core engine can do today.

### No interactive review

`dps recommend --accept ID` is the whole accept flow: list, pick an id, apply. There is no
`dps recommend --interactive` walking suggestions one at a time with a yes/no prompt. The
stdlib-only, scriptable posture of the rest of the CLI (`dps validate` has the same shape) was kept
rather than adding a second interaction style for one command.

### Verification re-runs the whole validator, not just the addressed rule

Applying a fix for `deps.warehouse-without-source` is re-checked against *every* validation rule,
not only confirmed to have cleared that one issue. This is intentional — a suggestion that fixes
one problem while introducing a `graph.cycle` is exactly the case the "never silent" rejection
exists for — but it means verification cost scales with the whole rule set, not with one rule.

### A rejected suggestion is not retried after another is accepted

Each of the `N` suggestions in one `recommend()` call is verified against the *same* original
project, independently. If suggestion A being applied would have made suggestion B safe (or
unsafe), that interaction is invisible — B is judged against the project as it was before A. Accept
one suggestion, then run `dps recommend` again on the result, to see what changed.

## Current limits

### One suggestion per `dps recommend --accept` invocation

No batch-accept. Applying three suggestions is three CLI invocations (each re-validating and
re-recommending from scratch), because applying one can change what remains safe to propose — see
above.

### `SuggestKnownTechnology` only ever proposes same-category alternatives

If no other plugin in the same `StackCategory` is installed, there is nothing to suggest, even if a
technology in an adjacent category would work. `TechnologyCatalog.technologies_in` is deliberately
scoped to one category (ADR-0010); broadening it is a bigger question about what "plausible
alternative" even means across categories.

### The report has no machine-readable form

No `--json`, matching `dps validate`'s own limitation and for the same reason: no consumer yet, and
the `Suggestion` and `RecommendationReport` shapes were chosen with serialization in mind.

### Every rule walks every issue and every component

No indexing, inherited from the same tradeoff `dps-validation` makes. Fine at the scale every
realistic project currently reaches.

## Not defects

- **No AI advisor.** M10. The port exists (`advisor.py`); nothing implements it and
  `Recommender` never calls one.
- **No generated artifacts.** M5.
- **No `dps validate --fix`.** Deliberately never built — see `docs/validation/limitations.md`.
  `dps recommend` is the subsystem that owns "propose a change to the model"; a validator that
  edits projects would be two subsystems sharing one name.
