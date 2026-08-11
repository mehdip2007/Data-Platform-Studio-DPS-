# API - Future Work

Ordered by when it is likely to be needed, not by size.

## Next

### Merging two versions

Optimistic concurrency landed in ADR-0016, so a conflict is now *detected*. What a user does about
it is still manual: load the newer version, reapply the change, save again.

A diff between the two versions, and a guided reapply, is the obvious next step - and it needs
typed project diffing, which ROADMAP has been deferring for want of a concrete consumer. This is
that consumer.

### `If-Match` on delete

`DELETE /v1/projects/{name}` removes a project and its whole history unconditionally. The same
header would let a client say "delete only if it is still at the version I looked at". Worth doing
when delete gets a UI - the Wizard has no delete button today.

### Real-time conflict awareness

A conflict is detected at save time, which is the last possible moment. "Someone else is editing
this" would move the discovery earlier, and needs a channel the API does not have (SSE or
websockets).

### A health endpoint

`GET /health` that round-trips the database, so an orchestrator can distinguish "the process is up"
from "the process can do its job". M9 is Docker-first deployment and is the consumer that makes it
worth having.

Worth splitting liveness from readiness when it lands: the server is deliberately *alive* without a
database, because two thirds of the API does not need one.

### Pagination

`GET /v1/projects` and the version list return everything. Cursor-based, on `version_number` for
versions and on `name` for projects - both are already ordered and unique, so no offset scan is
needed.

## When there is a client to justify it

### Stored-project operation variants

`POST /v1/projects/{name}/validate` and its siblings, as a strict addition to the stateless three.
The real prize is caching: the answer for version 7 is valid for as long as version 7 exists, which
an ETag expresses exactly.

Worth doing when a client demonstrates the re-upload is costing something measurable. Not before -
ADR-0013 rejected shipping both shapes speculatively.

### Partial reads for the Canvas

A Canvas that renders a graph wants components and connections, not settings blobs. If that turns
out to be the dominant read, the honest answers are a `?fields=` projection or GraphQL - and GraphQL
would mean a second schema language alongside the JSON Schema the model already publishes, which is
a real cost to weigh.

### Streaming or archived generation

`/v1/generate` returns every artifact in one body. A project large enough for that to hurt would
want a `.tar.gz`, or a stream - and would reopen whether generated artifacts belong in a response at
all, rather than in the store next to the project that produced them.

### Server-sent events for long operations

Generation and recommendation are fast today. If M10's AI copilot makes `/v1/recommend` a
multi-second call, a progress channel stops being a nicety.

## Larger, and gated on decisions not yet made

### Authentication, and the user model underneath it

There is no user anywhere in DPS. Adding auth means inventing one - which touches the model (does a
project have an owner?), the store (a tenant column, and every query filtered by it), and the API at
once.

The sequencing matters: a token check bolted onto a system with no identity model is theatre. This
needs its own ADR before any code, and probably its own milestone.

### Multi-tenancy

Follows the user model, not the other way round. The store's `name` uniqueness is currently global,
which is a decision that only looks wrong once there are two tenants.

### Deployment endpoints

M9. `/v1/generate` produces artifacts; something has to run them, watch them, and report what
happened. That is a different kind of endpoint - long-lived, stateful, and with a real failure story
- and it will not fit the request/response shape this increment established.

### Webhooks

"Tell me when this project changes." Cheap to describe, and it drags in delivery guarantees, retries
and a queue. Not before there is a second system that wants to know.

### Applying several suggestions at once

`suggestion_ids: [...]` on `/v1/recommend/apply`, applied in order, each against the result of the
last, stopping at the first that no longer applies. Wanted the moment a project has ten mechanical
gaps and a user is clicking Accept ten times.

Deferred until a client asks, because "stopping at the first that no longer applies" is a
partial-success shape that needs its own response type - which of the ids were applied, which was
refused, and what the project looks like now.

### Returning the post-apply report

`/v1/recommend/apply` returns the derived project; a client that wants the new issue list calls
`/v1/validate` next. Folding the report into the apply response would save a round trip and is
compatible to add. Worth measuring before adding - on loopback the second call is close to free.

### API keys for CI

Narrower than full authentication and genuinely useful earlier: a CI job that validates a project on
every commit wants a credential, not a user account. Might be the pragmatic first step, but it is
still an ADR.

## Explicitly not planned

- **A bespoke project type on the wire.** One definition of a project (ADR-0003). Clients derive
  what they need.
- **Server-side draft storage.** A "scratch project" is a draft store with extra steps, and the
  stateless operations exist precisely so drafts can stay in the client.
- **Applying suggestions without sending the draft.** The server does not hold one.
  `/v1/recommend/apply` takes the draft in the body like every other operation (ADR-0015).
- **`/v2` for its own sake.** The prefix exists so a breaking change is *possible*, not so one is
  planned.
