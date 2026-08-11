# ADR-0015 - Applying a suggestion is a server operation

## Status

Accepted - 2026-08-11.

## Context

M4 built a recommender that turns validation issues into proposed fixes, and M6 exposed it at
`POST /v1/recommend`. M7's Wizard is the first client that wants to *accept* one.

It cannot. On the wire a suggestion is:

```json
{
  "id": "recommend.connect-warehouse-source:models:writes-to:warehouse",
  "rule": "recommend.connect-warehouse-source",
  "summary": "Connect 'models' to 'warehouse' (writes-to), addressing 'deps.warehouse-without-source'.",
  "components": ["models", "warehouse"]
}
```

That is a sentence. The change it describes is not in it.

Server-side the change *is* present and typed - `AddConnection` carries a `Connection`,
`UpdateComponentTechnology` carries a `component_id` and a `technology`, and each implements
`apply(project) -> Project` over exactly one `Project.with_*` derivation (ADR-0010). The API's
`SuggestionModel` flattens all of that to four display fields, so the mutation is discarded at the
boundary.

[ADR-0013](ADR-0013-http-api.md) said applying was "a client-side operation: the client edits its
draft and calls `/v1/validate` again", and made a virtue of the server holding no draft. The first
half of that was wrong. The server not holding the draft is fine; it does not follow that the
client can compute the edit, because the client was never told what the edit is. A client's only
options today are to parse the English summary or to reimplement the rule.

`dps recommend --accept ID` has had this working since M4, in three lines:

```python
suggestion = report.by_id(args.accept)
updated = suggestion.apply(project)
save_project(updated, output)
```

The CLI can do it because it is in-process. The question is only how the browser reaches the same
code.

## Decision

### A new endpoint, stateless like the other three

```
POST /v1/recommend/apply
  { "project": <document>, "suggestion_id": "..." }
  -> { "project": <derived document> }
```

The server rebuilds the suggestion set from the **submitted** draft - validate, then recommend,
exactly as `POST /v1/recommend` does - looks the id up with `RecommendationReport.by_id`, calls
`suggestion.apply(project)`, and returns the derived document. It reads nothing and writes nothing.

This keeps the operations surface what ADR-0013 made it: pure functions of a submitted draft, safe
to call on something that has never been saved. The endpoint joins that surface rather than
qualifying it.

Rebuilding the suggestions rather than trusting an id from the client is what makes this safe. The
id is not a capability - it is looked up in a set the server just computed from the caller's own
document, so there is nothing to forge. A client cannot name a mutation the recommender would not
have proposed for exactly this draft.

### An id that is not in a fresh run is a 404

```json
{
  "error": "unknown_suggestion",
  "message": "No suggestion 'recommend.connect-warehouse-source:models:writes-to:warehouse' for this project. Suggestion ids are computed from the project they are proposed for, so one taken from an earlier draft will not be found after the draft changes. Call /v1/recommend again to get the current set.",
  "detail": { "suggestion_id": "...", "available": ["..."] }
}
```

This is the stale-UI case and it is common, not exceptional: the user takes a suggestion, edits
something else, then clicks Accept. `detail.available` lets a client refresh in place instead of
guessing.

**Applying the same suggestion twice is therefore a 404, and that is correct.** The first apply
closes the gap the suggestion addressed, so the second run does not propose it. Idempotency here
would mean pretending a fix that is already in place is still available.

### The response is a project, not a project and a report

The client calls `/v1/validate` afterwards if it wants the new issue list. Two round trips on
loopback is not a cost worth folding two operations into one endpoint for, and the endpoints stay
single-purpose - `apply` answers "what would this change produce", `validate` answers "is this
valid".

### `SuggestionModel` does not change

Four display fields, still. The mutation stays server-side, which is the point.

## Alternatives considered

**Fatten `/v1/recommend`: each suggestion carries the document applying it would produce.** One
round trip, no new endpoint, and the client just swaps its draft. Rejected on cost and honesty: an
N-suggestion response carries N complete project documents, every one computed whether or not the
user accepts any, and a project large enough to matter is exactly the project with the most
suggestions. It also conflates "here is what is wrong" with "here is the result of each possible
fix".

**Typed mutation fields on `SuggestionModel`, applied in TypeScript.** A discriminated union
(`add_connection` | `update_component_technology`) and the client performs the edit locally -
instant, no round trip. Rejected under ADR-0003. Model derivation would then exist in two
languages, and the TypeScript copy would not re-run the invariants `Project.with_*` re-runs, so a
client could construct a project the model itself would reject. The union would also have to grow
a case for every future suggestion type, in a second repository of knowledge about the model. The
round trip is cheap; a second definition of the model is not.

**Parse the `summary` string.** Named only to reject it. The summary is prose written for a human,
its wording is not a contract, and rules are free to change it.

**A stateful "session" holding the draft server-side.** Then apply is `POST
/sessions/{id}/apply`. Rejected: it reintroduces exactly the server-held draft ADR-0013 rejected,
and a scratch store is a draft store with extra steps.

**Do nothing; show suggestions read-only.** The Wizard lists what is wrong and what would fix it,
and the user makes the edit by hand. Genuinely defensible, and it is what M7 increment 1 already
does implicitly. Rejected because the teaching loop is the product: a beginner who can accept a
fix and watch the issue disappear learns the connection between the two, and one who retypes it by
hand mostly learns to retype.

## Consequences

**The Wizard's accept loop is three calls the client already has typed clients for:** `recommend`,
`apply`, `validate`. Nothing about the store, authentication, or the draft's location changes.

**One more place the recommender runs.** `apply` validates and recommends before it applies, so
accepting a suggestion costs roughly the same as asking for suggestions. On loopback, against a
project of realistic size, that is not worth optimising; if it ever is, the fix is caching per
document hash, not a stateful session.

**ADR-0013's "applying is client-side" line is now wrong** and is corrected in `docs/api/`. The
principle it was defending - the server holds no draft - is untouched and is what this endpoint is
built on. This ADR does not supersede ADR-0013; it corrects one claim about a consequence.

**Suggestion ids must stay deterministic for a given project.** They already are, being built from
the rule id and the components involved. This decision makes that a contract rather than an
implementation detail: a rule that made its ids random, or dependent on iteration order, would
break apply. Worth stating in `dps-recommendation`'s docs.

**A 404 on double-apply will look like a bug to someone.** It is documented in three places for
that reason.

## Future considerations

**Applying several suggestions at once.** `suggestion_ids: [...]`, applied in order, each against
the result of the last, stopping at the first that no longer applies. Wanted the moment a project
has ten mechanical gaps. Deferred until a client asks, because "stopping at the first that no
longer applies" is a partial-success shape that needs its own response type.

**Returning the post-apply validation report** alongside the project, saving a round trip. Cheap to
add compatibly, and worth measuring before adding.

**M10's `Advisor`.** An AI-proposed suggestion goes through the same verify-by-validating gate as a
deterministic one (ADR-0010), so it arrives at this endpoint as an ordinary `Suggestion` with an
id. Nothing here needs to change for it - which is the test of whether this is the right shape.

**Reopening this decision.** If the Canvas (M8) turns out to want optimistic local application for
responsiveness - applying instantly and reconciling with the server - the typed-mutation
alternative comes back, and with it the ADR-0003 problem it carries. That would be a new ADR.
