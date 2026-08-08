# ADR-0010: Recommendation representation and the deterministic recommender

## Status

Accepted (2026-08-07, M4).

## Context

ROADMAP.md left M4 with one question explicitly open: is a recommendation a whole candidate
`Project`, or a patch? A whole project is simpler to construct and trivial to diff against the
current one, but it cannot be reviewed one change at a time - accepting it means accepting
everything, and two suggestions that both touch unrelated parts of the model cannot be combined
independently. A patch is reviewable per-change, which is what `dps recommend`'s accept/reject
flow needs, but "patch" is not yet a shape - inventing a generic diff format is exactly the kind of
speculative design ROADMAP.md's "Deferred, with a reason" section warns against ("Typed project
diffing - waiting on a concrete consumer, so its shape is not guessed").

M4 is that consumer, but it does not need a *generic* diff format. `Project`'s own docstring
already anticipates this:

> The `with_*` methods here are the vocabulary for [editing] ... which is what makes it safe for
> the recommendation engine (and later the AI advisor) to propose changes as ordinary values that
> can be diffed, reviewed, and discarded.

Three more questions follow from picking that shape:

1. What proposes a suggestion, and what is it allowed to look at?
2. What stops the recommender from proposing something that makes the project worse - ROADMAP.md's
   promise that "the deterministic layer validates every suggestion it makes"?
3. What does the deterministic engine need from the plugin world that `TechnologyCatalog` does not
   yet expose?

## Decision

### A `Suggestion` is a small object that applies exactly one `with_*` derivation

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

No new patch format. `apply` calls one of `Project.with_component`, `with_updated_component` or
`with_connection` and nothing else - the model's own edit vocabulary (ADR-0003) *is* the patch
representation. This is the same move ADR-0008 made for `Rule`: a small Protocol-shaped object
rather than a data-only diff type, so a suggestion can carry behaviour (`apply`) instead of a
generic operation an interpreter must dispatch on. A `Proposal` is `RecommendationReport.suggestions`
- an ordered tuple, not a single combined patch - so each is independently reviewable and
independently discardable, which is the property a whole-`Project` proposal does not have.

Concrete suggestions live beside the rules that produce them: `AddConnection` (wraps a `Connection`,
applies via `with_connection`) and `UpdateComponentTechnology` (wraps a replacement `Component`,
applies via `with_updated_component`). Both are frozen dataclasses, structurally conforming to the
Protocol - no shared base class, for the same reason `MissingCounterpart` needs none in
`dps-validation`.

### The recommender validates every suggestion it proposes, by actually validating

`Recommender.recommend` takes the issues already found (`ValidationReport.issues` from a prior
validate) and a `Validator`. For every suggestion a rule proposes, the engine applies it to a
throwaway candidate project and re-validates that candidate with the same `Validator` the caller
would otherwise use. A suggestion whose candidate introduces an error absent from the original
report is **rejected**, with the new error's message as the reason, and never offered to the user.
A suggestion whose `apply` itself raises - a rule proposing something structurally impossible - is
reported as `recommendation.suggestion-failed`, not silently dropped.

This is a literal reading of "the deterministic layer validates every suggestion it makes", not a
figure of speech: there is no separate, lighter-weight consistency check invented for this purpose.
The engine re-runs the same rules everything else in the system is held to. The cost is an extra
validation pass per suggestion, acceptable because a project is small (tens of components) and
recommendation is not on a hot path.

`RecommendationReport` therefore carries three buckets, not one: `suggestions` (verified safe),
`rejected` (would introduce a new error, kept visible with why - the charter's "never silent"
principle applies to a recommender's own output, not only to the project it looks at), and
`failures` (a rule or a suggestion's own `apply` raised).

### `dps-recommendation` depends on `dps-core` and `dps-validation`

A deliberate departure from ADR-0008's "depends on `dps-core` only" rule for `dps-validation`
itself. `dps-validation` had no need to run *itself* recursively; `dps-recommendation` does, because
the thing that makes a suggestion trustworthy is validating it, and reimplementing a second, smaller
validator inside the recommender would be exactly the kind of parallel implementation ADR-0001
exists to prevent. `dps-recommendation` still does not depend on `dps-plugin-sdk` - it receives a
`Validator` and a `TechnologyCatalog` already wired to the registry, the same way `dps-validation`
receives its ports, so the plugin world still reaches it only through core-declared seams.

### `TechnologyCatalog` gains `technologies_in(category)`

The one rule in this milestone that needs to know *which* technology to propose -
`technology.unknown`, whose own remedy already says "or check the spelling. `dps plugins list`
shows what is available" - needs to enumerate installed technologies in a category, not just look
one up. `profile_for` cannot answer that. The port gains:

```python
def technologies_in(self, category: StackCategory) -> tuple[TechnologyProfile, ...]: ...
```

`PermissiveTechnologyCatalog` returns `()`. `Registry` implements it by filtering already-loaded
plugins by manifest category - no new data, an existing projection exposed a second way. This is a
breaking change to a `Protocol`, acceptable under the same reasoning ADR-0009 used for widening
`PluginRules.validate`: nothing outside this repository implements `TechnologyCatalog` yet, so the
break is contained and the alternative - a second, recommendation-only catalog port - would
duplicate the seam ADR-0006 built for exactly this question.

### No new component technology is proposed for a missing category

`deps.streaming-without-consumer` and its siblings are deliberately **not** turned into "add a new
component" suggestions in this milestone. Their own remedies name two or three plausible categories
("a transformation or processing component"), and picking one on the user's behalf is a judgement
call the deterministic engine has no basis for - unlike `technology.unknown`, where the fix is
narrow (the same category, an installed alternative). Where the project already contains a
component in one of the remedy's named categories with no qualifying edge, `ConnectExistingCounterpart`
proposes wiring them together instead: never inventing a component, only proposing the connection
the two already-declared components are missing. See Future considerations.

### The AI layer sits behind an `Advisor` port that nothing calls yet

```python
@runtime_checkable
class Advisor(Protocol):
    def advise(self, context: RecommendationContext) -> Iterable[Suggestion]: ...
```

Declared so the shape exists and the deterministic engine's dependency direction toward it is
fixed, matching ROADMAP's "the AI layer behind a port, so the deterministic engine works without
it." Nothing implements it in M4; `Recommender` does not take one yet. Wiring it in - and routing
its output through the same verify-by-validating gate every other suggestion goes through - is left
to M10, where the AI copilot's actual constraints (cost, latency, what context an AI call needs)
are known rather than guessed.

## Alternatives considered

**A whole candidate `Project` per proposal.** Trivial to construct and to diff. Rejected: it fails
the stated requirement that a proposal be "reviewable one change at a time" - accepting means
accepting the whole candidate, and two independently-generated candidates cannot be merged without
inventing a merge rule the model has no concept of.

**A generic `Patch`/operation type** (`AddNode`, `RemoveEdge`, ... as a reusable diff vocabulary
usable outside recommendation too). Rejected for now: ROADMAP.md already flags typed project
diffing as waiting on a concrete consumer. `Suggestion.apply` *is* that consumer's need, fully met by
calling existing `with_*` methods; generalising it into a standalone diff type ahead of a second
consumer is exactly the speculative design the deferral was written to avoid.

**Trusting rules to propose only safe suggestions, with no re-validation.** Cheaper - one validation
pass instead of one per suggestion. Rejected: it makes "the deterministic layer validates every
suggestion it makes" a documentation claim rather than a property of the code, and the first rule
that gets this wrong (for instance, an orchestrates suggestion that closes a cycle) would ship a
recommender that makes things worse.

**A second, cheaper `TechnologyCatalog`-like port scoped to recommendation.** Avoids widening a
`Protocol` two other packages already implement. Rejected: `PermissiveTechnologyCatalog` and
`Registry` are the only implementers, so the break is free today and never again, and a second port
answering an overlapping question is the duplication ADR-0006 was written to prevent.

## Consequences

- A suggestion is inert data plus one call into the model's own edit vocabulary. Nothing new has to
  learn how to interpret a diff format; the interpreter is `Project` itself.
- `dps-recommendation` cannot be used without a `Validator`, unlike `dps-validation`, which needs
  nothing from outside `dps-core`. This is the one place in the workspace where an "inner" package
  depends on a package one layer out from it in the M2-M4 sequence; it is bounded to
  `dps-validation` only, not to `dps-plugin-sdk` or any outer layer.
- `technologies_in` is a second way to ask a question `profile_for` already answers piecemeal;
  `Registry` answers both from the same loaded state, so there is no new failure mode to reason
  about.
- Suggesting new components for a missing category is out of scope until there is a principled way
  to pick among plausible categories, which is an honest gap rather than a deferred convenience.
- Every suggestion costs a full validation pass. Fine at the sizes this system targets; would need
  revisiting if `Recommender` were ever run in a hot loop rather than once per `dps recommend`
  invocation.

## Future considerations

- **Choosing among plausible categories for a missing layer**, once there is a basis for
  preferring "processing" over "transformation" - likely the AI advisor's first real job, since it
  is exactly the kind of judgement call the deterministic layer is not equipped to make.
- **The `Advisor` port gaining a real implementation** in M10, with its suggestions routed through
  the same accept/reject/verify pipeline as the deterministic rules - no new pipeline, just a new
  source of `Suggestion` values.
- **Combining multiple accepted suggestions in one `dps recommend --accept-all`.** Currently each is
  applied and re-validated independently against the *original* project; applying several in
  sequence and re-validating the cumulative result is a natural CLI-layer extension once there is
  demand for it.
- **A generic project-diff type**, if a second consumer (the Canvas's undo stack, say) ever needs
  one. `Suggestion` is not designed to generalise into it without review.
