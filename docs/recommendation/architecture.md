# Recommendation Engine - Architecture

## Position in the system

```
                    dps-cli
                   /       \
                  v         v
      dps-recommendation  dps-plugin-sdk
                  \         /
                   v       v
             dps-validation
                    |
                    v
                dps-core
```

`dps-recommendation` depends on `dps-core` **and** `dps-validation`, not on the plugin SDK
(ADR-0010). That second dependency is a deliberate departure from `dps-validation`'s own
core-only rule ([ADR-0006]): verifying a suggestion means actually running a `Validator` against
the candidate it would produce, and there is no honest way to do that without depending on it.

| Port | Question it answers |
|---|---|
| `TechnologyCatalog` | What layer does this technology sit in, and what else fills this category? |

Only one port, not three. Settings validation and plugin-contributed rules are already covered by
the `Validator` the engine calls to verify — there is nothing left for the recommender itself to
ask the plugin world beyond "what could fill this category" (`TechnologyCatalog.technologies_in`).

`dps-cli` passes the plugin `Registry` as the catalog, and its own `Validator` (also wired to the
registry) as the verifier.

## Module layout

```
dps-recommendation/src/dps/recommendation/
├── suggestion.py   the Suggestion Protocol, AddConnection, UpdateComponentTechnology
├── rule.py         the RecommendationRule Protocol
├── advisor.py       the Advisor Protocol (M10 seam, unused by the engine)
├── context.py      RecommendationContext
├── report.py       RecommendationReport, RejectedSuggestion
├── engine.py       Recommender
└── rules/
    ├── dependencies.py  ConnectExistingCounterpart, seven instances
    └── technology.py    SuggestKnownTechnology
```

## What a suggestion is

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

`apply` calls exactly one of `Project`'s own `with_*` methods. `AddConnection.apply` calls
`with_connection`; `UpdateComponentTechnology.apply` calls `with_updated_component`. There is no
generic patch type: a `Suggestion` is not a diff format, it is a value that knows how to produce
one derived project. See [ADR-0010] for the alternatives this ruled out — a whole candidate
`Project`, and a generic `Patch`.

## What a rule is

```python
@runtime_checkable
class RecommendationRule(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def description(self) -> str: ...
    def propose(self, context: RecommendationContext) -> Iterable[Suggestion]: ...
```

Deliberately the same shape as `dps.validation.rule.Rule`, answering "what would fix this" instead
of "what is wrong". A rule proposes; it never applies, and never decides whether its own proposal
is safe — that judgement belongs to the engine, uniformly, for every rule.

## The parameterised rule, again

`ConnectExistingCounterpart` is one frozen dataclass instantiated seven times by
`category_rules()`, mirroring `dps.validation.rules.dependencies.MissingCounterpart` — the same
shape answers seven `deps.*` issues: a category to look in, a role the new edge must have, and a
direction (`inbound`). Each instance still carries its own stable `id`, so the two rule sets read
as counterparts: `deps.streaming-without-consumer` (validation) pairs with
`recommend.connect-streaming-consumer` (recommendation).

`SuggestKnownTechnology` stands alone: it is the only rule allowed to propose a different
*technology* rather than only a connection, and it is narrow on purpose — an installed alternative
in the *same* category, never a judgement call about which category should fill a gap.

## Where a rule's dependencies come from

Neither rule takes anything in its constructor. Everything a rule needs — the project, what is
currently wrong with it, the catalog — arrives through `RecommendationContext`, mirroring
`RuleContext`. `SuggestKnownTechnology` reads `context.catalog.technologies_in(component.category)`
directly rather than taking a catalog reference at construction time, the same reasoning
`dps-validation`'s architecture doc gives for constructor injection: a dependency two rules share
belongs in the context; the catalog is one every rule may want, so it lives there instead.

## Verification: the engine's real job

```python
candidate = suggestion.apply(project)
candidate_errors = frozenset(self._validator.validate(candidate).errors)
new_errors = candidate_errors - original_errors
```

Everything else in `Recommender.recommend` exists to make this comparison safe to run
unconditionally: rule exceptions and `apply()` exceptions are both caught and converted to
`Issue`s before they can interrupt the loop, the same failure-isolation posture
`dps.validation.engine.Validator` takes toward a rule that raises. A suggestion is rejected, not
silently dropped, when the comparison finds a new error — the rejection carries the new errors'
own `str()` as its reason, so "why was this held back" is never a guess.

## Failure isolation, twice over

There are two independent things that can go wrong, and the engine treats them as two independent
failure classes:

- **A rule raises while proposing** — `recommendation.rule-failed`. Whatever that rule would have
  proposed is not proposed; every other rule still runs.
- **A suggestion's own `apply()` raises** — `recommendation.suggestion-failed`, attributed to the
  suggestion's `components`. This is different from a *rejection*: rejection means applying it
  succeeded but made the project worse; failure means applying it did not succeed at all.

## Determinism

`RecommendationReport.of()` sorts `suggestions` and `rejected` by `(rule, id)`, and `failures` by
`Issue.sort_key` — the same reasoning `ValidationReport` is sorted for: a report is rendered,
diffed, and asserted on, and an order that depends on which rule happened to run first would make
every one of those unstable for no reason.

[ADR-0006]: ../architecture/ADR/ADR-0006-plugin-model.md
[ADR-0010]: ../architecture/ADR/ADR-0010-recommendation-representation.md
