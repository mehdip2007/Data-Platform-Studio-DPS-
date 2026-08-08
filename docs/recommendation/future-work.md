# Recommendation Engine - Future Work

Ordered by what unblocks the most.

## Next milestone (M10 - AI Advisor)

### Implement `Advisor`

`advisor.py` declares the port; nothing implements it and `Recommender` never calls one. The AI
layer reasons about the project and produces `Suggestion`s the same apply-and-revalidate gate
scrutinizes — it never edits the model or deployment files directly. This is the milestone the
whole M4 design was shaped to make cheap: adding a caller for `Advisor.advise` alongside
`RecommendationRule.propose` inside `Recommender.recommend`, both feeding the same verification
step.

**Waits on:** M10, and a decision about which model/API the advisor calls — out of scope for this
engine, which only needs the `Suggestion` it hands back.

### Let an advisor invent a new component

The deterministic rules deliberately never do this (see limitations.md). An AI advisor reasoning
about the whole project, rather than matching a fixed category pattern, is the point at which
"which technology should fill this layer" stops being an ungrounded guess.

**Waits on:** `Advisor` existing at all, and a decision about whether `Suggestion` needs a fourth
implementation (`AddComponent`) or whether `apply()`'s existing vocabulary is enough — a component
addition is still one `Project.with_component` call, so it may not need one.

## Soon after

### Recommend a valid setting

`settings.schema` issues have no recommendation rule (see limitations.md). Plugin-owned, since the
valid range for any given field is arbitrary and plugin-specific — plausibly a new capability-module
hook alongside the existing `validate` one in `PluginRules`.

**Waits on:** a second plugin wanting to write one; one data point is not a pattern.

### `--json` output

Same reasoning as `dps validate`'s: for CI, editor integration, and the eventual frontend, once a
consumer exists to shape it around.

**Waits on:** a consumer.

### Batch accept

`dps recommend --accept-all` or similar, applying every currently-safe suggestion in one pass.
Currently deferred because accepting one can change what remains safe (limitations.md) — a batch
mode has to decide whether it re-verifies between each application (slow, but honest) or verifies
once against the original project (fast, but can silently compound two suggestions that are each
safe alone and unsafe together).

**Waits on:** deciding which of those two semantics `--accept-all` promises, which deserves being
written down before it ships, not discovered from a bug report.

## Later

### Suggestion namespacing for plugin-contributed rules

Nothing today lets a plugin contribute a `RecommendationRule`, unlike `dps-validation`'s
`ComponentRuleProvider`. If that lands, its rule ids need the same `technology.*` prefixing
question `dps-validation`'s future-work already raises for `ComponentRuleProvider`.

**Waits on:** a plugin wanting to propose its own fixes, which is a stronger requirement than a
plugin wanting to flag its own problems.

### Interaction between suggestions

Modeling "these two suggestions conflict" or "this suggestion supersedes that one" explicitly,
rather than leaving it to be discovered by re-running `dps recommend` after each accept.

**Waits on:** evidence that sequential re-running is actually a friction point once real projects
exercise this more than the current rule set does.

### Rule documentation pages

One page per rule id with a worked example, mirroring the same future-work item in
`dps-validation`, and for the same reason — useful once ids stop changing shape.

**Waits on:** the M10 advisor landing; documenting eight rules that are about to sit next to
AI-generated ones is worth doing once, not twice.

## Explicitly not planned

- **A generic patch/diff format.** `Suggestion.apply` calling one `Project.with_*` method is the
  whole representation (ADR-0010). Nothing here needs more expressiveness than that.
- **Recommendations that skip verification.** Every suggestion is applied and re-validated before
  it can reach a report, with no fast path that trusts a rule's own judgement.
- **A second issue type for recommendation.** Failures reuse `dps.core.issues.Issue`, the one
  vocabulary shared by every layer (ADR-0008).
