# ADR-0016 - Optimistic concurrency on save

## Status

Accepted - 2026-08-11.

## Context

The store is append-only (ADR-0012). Every save inserts a new version, and a `SELECT ... FOR
UPDATE` on the project row serialises the numbering so two concurrent saves cannot claim the same
`version_number`.

That protects the *counter*. It does not protect the *work*.

Two people open project `analytics` at version 3. Both edit. Both save. The store now holds
versions 4 and 5, and version 5 was derived from version 3, so it does not contain version 4's
change. Nothing was corrupted and nothing was overwritten - version 4 is still there, intact and
loadable - but the second author has silently reverted the first, and neither was told. The history
records what happened; nobody reads history at the moment they need to.

This was deferred twice, both times for the same reason: a conflict needs a client to report it to.
M6 increment 1 built the store with no client. M6 increment 2 built an API with no UI. **M7
increment 2 built the UI**, and with it a Save button - so the reason for deferring has expired,
and what is left is a live data-loss path in a product a team is meant to use.

The remaining question is what a client sends to express "I edited version 3", and what it gets
back when that is no longer true.

## Decision

### The port gains an optional expectation

```python
async def save(
    self, project: Project, *, expected_version_number: int | None = None
) -> ProjectVersionInfo: ...
```

`None` means "no expectation" and behaves exactly as before: append whatever is there. Every
existing caller keeps working, and a caller that does not care about concurrency does not have to
learn about it.

An integer means "this project's newest version must be exactly N; refuse otherwise". **`0` means
"this project must not exist yet"**, which is the create-only case and needs no separate flag.

### `VersionConflictError` joins the other core errors

```python
class VersionConflictError(DpsError):
    name: str
    expected: int
    actual: int
```

In `dps.core.errors`, alongside `ProjectNotFoundError`, with a message that explains what happened
*and why it matters* rather than reporting two numbers:

> Project 'analytics' is at version 5, not the version 3 this save expected. Someone else saved
> while you were editing, so saving now would append work derived from an older version and
> silently revert theirs. Load version 5, reapply your change, and save again.

### On the wire it is `If-Match`, because that is what `If-Match` is for

```
POST /v1/projects
If-Match: "3"
```

HTTP already has this exact mechanism, and inventing an `expected_version_number` body field would
be a private re-spelling of a standard header. The entity tag is the `version_number` as a quoted
string.

`GET /v1/projects/{name}` and `GET /v1/projects/{name}/versions/{n}` therefore return `ETag:
"<version_number>"`, so the round trip is the ordinary one: read a project, keep its ETag, send it
back on save. A client never has to construct the value itself.

`If-Match: "0"` is "must not exist yet". Strictly, HTTP spells that `If-None-Match: *`; supporting
both would mean two code paths for one idea, and `"0"` follows from `version_number` being 1-based.
This is a documented narrowing of the header, not a misuse of it - the semantics (refuse unless the
resource is in the state I name) are exactly `If-Match`'s.

A malformed `If-Match` is a `400`, not an ignored header. Silently dropping the protection a client
asked for is the worst available option.

### The conflict is a `409`

```json
{
  "error": "version_conflict",
  "message": "Project 'analytics' is at version 5, not the version 3 this save expected. ...",
  "detail": { "name": "analytics", "expected": 3, "actual": 5 }
}
```

`409 Conflict`, not `412 Precondition Failed`. Both are defensible and `412` is the letter of the
spec for a failed `If-Match` - but the state that failed is *the resource's version*, which is what
`409` describes, and the client's recovery is a merge rather than a retry. `detail.actual` is what
makes recovery possible: the client can load exactly that version.

### The check happens inside the existing lock

`SELECT ... FOR UPDATE` is already held across the read of `MAX(version_number)` and the insert.
The comparison goes between them, under the same lock, in the same transaction. There is no new
locking, no new round trip, and no window in which the check can pass and then stop being true.

This is the whole reason the lock was worth having in M6: it turns out to have been the hard part
of a feature that had not been designed yet.

### The Wizard sends what it loaded

The persistence store tracks the `version_number` it last loaded or saved and sends it on the next
save. On a `409` it says who is at fault in the honest direction - somebody else saved - shows both
numbers, and offers to load the newer version. It does **not** auto-merge.

A draft that has never been saved sends nothing: a first save is not a conflict.

## Alternatives considered

**Do nothing; the history has everything.** Append-only means no version is ever lost, and version
4 remains loadable forever. Rejected because "your work is recoverable by someone who knows to look
for it" is not the same as "your work is safe". The person who needs to know is the one who just
pressed Save, and they have no reason to suspect anything.

**Last-write-wins, stated loudly in the docs.** Cheapest possible option, and honest. Rejected: a
documented data-loss path is still a data-loss path, and the cost of avoiding it here is one
integer compared under a lock that already exists.

**Pessimistic locking - check out a project, hold it, release it.** No conflicts by construction.
Rejected: it needs a lock owner (there is no user model), a lease timeout, and a story for the
laptop that closed its lid mid-edit. It trades a rare, recoverable conflict for a common,
unrecoverable stuck lock.

**Automatic three-way merge.** The model is a document with a known structure, so merging two edits
is *possible*. Rejected for now as the wrong thing to build first: a merge that silently produces a
project neither author wrote is worse than a conflict that asks. The conflict has to exist before a
merge can be offered as an alternative to it, and this ADR is what makes it exist.

**An `expected_version_number` field in the request body.** Simpler to read than a header, and
symmetrical with the `suggestion_id` field on `/v1/recommend/apply`. Rejected because `If-Match` is
the standard mechanism for precisely this, pairs with `ETag` so the client never constructs the
value, and keeps a concurrency control out of the document payload - the body is the project, and
the project has no opinion about who else is editing it.

**Content hashing instead of a counter.** An ETag over the document rather than the version number,
so two identical saves do not conflict. Rejected: the counter is already unique, already indexed
and already the version's address, and hashing would make a save that reformats nothing collide
with one that changes everything.

## Consequences

**The data-loss path closes**, for any client that sends the header. Clients that do not are
unaffected, which is the cost of making it optional: `If-Match` is opt-in protection, and a client
that forgets it gets M6's behaviour. That is deliberate - a mandatory header would break every
existing caller and the CLI's ordinary single-user save.

**One more thing every `ProjectRepository` implementation must do.** The behavioural contract in
`tests/contract/project_repository.py` gains the cases, so both implementations are held to it and
any future one is too.

**A conflict costs the user a reload and a re-edit.** No merge, no rebase, no partial application.
For a project document edited by a person that is proportionate; it would not be for a Canvas with
two people dragging nodes at once, which is where M8 will have to revisit this.

**`ETag` on the read endpoints is a small public-interface commitment.** It appears in the committed
OpenAPI schema and clients may come to rely on the value being the version number. Changing it
later would be a breaking change.

**The 409 has to be readable.** A conflict is the one error a non-technical user will meet in normal
use, so the message says what happened, why it matters and what to do - not "precondition failed".

## Future considerations

**Merging.** Now that a conflict is detectable, "load theirs, reapply mine" is a workflow the UI can
assist with - a diff between the two versions, then a guided reapply. That needs typed project
diffing, which ROADMAP has been deferring for want of a concrete consumer. This is the consumer.

**`If-Match` on delete.** `DELETE /v1/projects/{name}` currently removes a project and its whole
history unconditionally. The same header would let a client say "delete only if it is still at the
version I looked at". Worth doing when delete gets a UI - the Wizard has no delete button today.

**Real-time awareness.** A conflict is detected at save time, which is the last possible moment. A
"someone else is editing this" indicator would move the discovery earlier, and needs a channel the
API does not have (SSE or websockets).

**M8's Canvas may reopen this.** Two people dragging nodes on one graph conflict constantly, and a
save-time 409 per drag would be unusable. That is CRDT or operational-transform territory, a
different decision entirely, and it would supersede this ADR rather than extend it.
