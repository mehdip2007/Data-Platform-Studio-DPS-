# API - Known Limitations

What the server deliberately does not do, and what it cannot do yet.

## Read this one first

### Nothing is authenticated

Every endpoint is open. Anyone who can reach the port can read every project, save over any
project, and `DELETE` any project along with its entire version history. There is no token, no
session, no user, no ownership check.

**Do not expose this server to a network you do not control.** `dps serve` binds `127.0.0.1` by
default for exactly this reason, and `--host 0.0.0.0` is a decision to be made deliberately.

This is a deferral, not an oversight. DPS has no concept of a user anywhere - not in the model, not
in the store, not in any ADR. Adding authentication means first inventing a user, which is an ADR of
its own and probably a milestone of its own. Shipping a token check over a system with no identity
model would be security theatre.

## By design

### The operations are stateless, and that costs an upload

`/v1/validate`, `/v1/recommend` and `/v1/generate` take the whole project in the body every time.
A client that already saved still re-uploads to ask a question about it.

That is the trade ADR-0013 made knowingly: the alternative cannot express a *draft*, and a draft is
what the Wizard and the Canvas spend all their time holding. Stored-project variants remain a strict
addition later.

### Validation and persistence do not know about each other

`POST /v1/projects` does not validate. A project with nine errors saves cleanly.

That is the same posture the store already takes, and it is right: an architecture mid-design is
exactly what someone wants to save and come back to. Generation is gated because broken output is
worse than no output; storage is not, because refusing to save work in progress is worse than
storing it.

### Artifacts come back in the response, not on disk

`/v1/generate` writes nothing. The server has no output directory and no business choosing a path
on the client's machine.

### Applying a suggestion means sending the draft back

`/v1/recommend/apply` takes the draft *and* the suggestion id, because the server holds no draft to
apply anything to. It rebuilds the suggestion set from what you send, applies the one you named,
and returns the derived document; you then call `/v1/validate` yourself if you want the new issue
list.

Two consequences that surprise people, both deliberate (ADR-0015):

- **A stale id is a 404.** Ids are computed from the project they were proposed for, so one taken
  before an unrelated edit will not resolve afterwards. `detail.available` carries the current set.
- **Applying the same suggestion twice is a 404.** The first apply closed the gap, so the second
  run does not propose it.

Only one suggestion per call. Batch application is in [future-work.md](future-work.md).

### The plugin set is frozen at startup

Discovery runs once. A plugin installed while the server is running is invisible until it restarts -
including to `GET /v1/technologies`.

Per-request discovery would mean a filesystem walk on every keystroke of every connected client.
This is the right trade for a server and the wrong one for a CLI, which is why the two composition
roots differ.

### One version prefix, no content negotiation

Routes live under `/v1`. There is no `Accept`-header versioning and no per-endpoint version.

## Current limits

### A save without `If-Match` can still lose an edit

Optimistic concurrency is **opt-in** (ADR-0016). Send `If-Match: "<version_number>"` and a save
that would append work derived from a superseded version is refused with a `409`. Omit it and the
save appends unconditionally - two clients that both loaded version 3 produce versions 4 and 5,
and version 5 does not contain version 4's change.

That default is deliberate: a mandatory header would break every existing caller and would make the
single-user CLI save ceremonial. The cost is that a client which forgets the header gets the old
behaviour silently. The ETag is on every load response precisely so forgetting takes effort.

Only saves are guarded. `DELETE /v1/projects/{name}` still removes a project and its whole history
unconditionally.

### No pagination

`GET /v1/projects` and `GET /v1/projects/{name}/versions` return everything. Fine for a laptop and a
few hundred versions; not fine for a busy multi-user server, which is a problem to solve when there
is one.

### No rate limiting, and the operations are the expensive ones

`/v1/generate` runs Jinja2 over every component; `/v1/recommend` applies and re-validates every
candidate suggestion. Both are CPU-bound, unauthenticated, and unbounded. A client in a loop is a
denial of service, and there is nothing in front of it.

Mitigated only by the loopback default.

### No request size limit

A project document is small in practice, and nothing enforces that it is.

### No health or readiness endpoint

There is nothing for a container orchestrator to probe. Scoped out of this increment; M9 is
Docker-first deployment and is where it has a consumer.

### Everything is returned whole, including generated artifacts

A large project's artifacts arrive in one response body. There is no streaming and no archive
format.

### `503` is the only signal that the store is down

The server starts without a database and reports `503` per request from the persistence routes. It
does not retry, and it does not report the outage anywhere except in the response to whoever
happened to ask.

## Not defects

- **`/v1/validate` returns `200` for an invalid project.** The status says whether the question was
  answered. See [api.md](api.md#status-codes).
- **The project in a request body is the project file, not a nicer API type.** One definition of a
  project, on purpose (ADR-0003). A client that wants a flatter shape derives it.
- **No frontend.** M7 and M8. This increment is what makes them possible.
- **No deployment endpoints.** M9. `/v1/generate` produces the artifacts; nothing runs them.
