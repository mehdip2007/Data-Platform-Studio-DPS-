# ADR-0013 - The HTTP API

## Status

Accepted - 2026-08-10.

## Context

M6's first increment made a project something that outlives a file: `dps-backend` stores each
version as the canonical JSON document, behind the `ProjectRepository` port (ADR-0012). The
increment stopped there deliberately, because the store had no remote client.

M7 (Wizard) and M8 (Canvas) are both browsers. Neither can call a Python function, so everything
DPS can do has to become reachable over HTTP before either can exist. That makes this increment the
first time the system is asked a question it has so far avoided: **is the server a place where work
happens, or a place where projects are kept?**

The question is not rhetorical, because it decides the shape of every endpoint.

A project under construction is not saved yet. A user dragging a component onto the Canvas, or
answering the third question in the Wizard, has a draft in the browser that has never been written
anywhere - and that draft is exactly what they want checked. If validation only answers questions
about stored projects, then either the client cannot show feedback until the user commits, or every
keystroke appends a version to an append-only store whose history is meant to mean something.

Against that: operations over stored projects are addressable and cacheable. `POST
/projects/analytics/validate` names a thing that exists, its answer is valid for as long as version
7 is version 7, and a client that already saved need not re-upload the whole document to ask about
it.

There is a second, quieter decision underneath. The core owns a document format that is already
versioned, already round-trips exactly (ADR-0004), and already has a published JSON Schema. An HTTP
API is under constant pressure to invent its own request and response types - flatter, prettier,
tuned to one screen. Every one of those is a second definition of a project that can drift from the
first.

## Decision

### The API is a separate distribution

`dps-api`, exposing `dps.api`, joins the workspace as the eighth distribution. It depends on
`dps-core`, `dps-plugin-sdk`, `dps-validation`, `dps-recommendation`, `dps-generation` and
`dps-backend`.

It is **not** added to `dps-backend`. `dps-backend` is a persistence adapter, and folding a web
framework into it would force FastAPI, Starlette and their transitive dependencies on every future
consumer of the store - including the CLI, which needs a database and no HTTP server at all.

`dps.api` is an outer layer under ADR-0001. It is the composition root: the place that runs plugin
discovery, builds the engines from the resulting `Registry`, constructs the repository from
`$DPS_DATABASE_URL`, and hands them to route handlers. The core continues to import nothing
outward.

### Operations take a project in the body. Persistence is its own surface.

```
POST /v1/validate     { "project": <document> }  -> a validation report
POST /v1/recommend    { "project": <document> }  -> suggestions
POST /v1/generate     { "project": <document> }  -> rendered artifacts

POST   /v1/projects                      -> save a new version
GET    /v1/projects                      -> every project
GET    /v1/projects/{name}               -> the newest version
GET    /v1/projects/{name}/versions      -> the version list
GET    /v1/projects/{name}/versions/{n}  -> exactly that version
DELETE /v1/projects/{name}               -> the project and its history
```

The three operations are stateless: they read nothing from the store and write nothing to it. They
are pure functions of the submitted document, which is what lets a client ask about a draft.

The store is a separate surface with no opinion about what the operations do.

This costs a re-upload of the document on every call for clients that have already saved. That is
accepted: a project document is small, the alternative forces a save before a question can be
asked, and the stored-project variants remain available later as a strict addition (see *Future
considerations*).

### The wire format is the canonical document, not an API type

The `project` field in every request body, and the project in every store response, is byte-for-byte
the document `project_to_document` produces and `project_from_document` consumes - the one described
by `docs/reference/project-model.schema.json`, carrying its own `schema_version`.

The API defines response types for things that have no document form (reports, suggestions, version
listings) but it does **not** define a project type. There is one definition of a project in this
system and the API is a consumer of it, exactly like the codec and the CLI.

A consequence worth stating plainly: a client can `GET` a project and `POST` it straight back
without translation, and a document saved by the CLI is readable by the API and vice versa, because
there is nothing to keep in sync.

### Status codes are chosen by what the caller can do about it

| Situation | Status | Why |
|---|---|---|
| A report was produced | `200` | Including a report full of errors. |
| A version was saved | `201` | With the new version in the body. |
| A delete succeeded | `204` | |
| The body is not a valid project document | `422` | The request could not be understood as a project. |
| `generate` on a project with validation errors | `422` | Generation is gated (ADR-0011); there is nothing to return. |
| `generate` produced no artifacts | `422` | With the problems, so the caller learns no plugin had a template. |
| No such project, or no such version | `404` | From `ProjectNotFoundError`. |
| The database is unreachable | `503` | The request was fine; the server is not. |

**A project with validation errors is a `200` from `/validate`.** "Your project has nine errors" is
a successful answer to "is my project valid", and a client that has to inspect a `4xx` body to find
the report it asked for has been made to work for no reason. The status describes whether the
question was answered, not whether the answer was good news.

Every error response carries the same body, so a client writes one error path:

```json
{
  "error": "project_not_found",
  "message": "No version '9.9.9' of project 'analytics' in this repository. The version
              string is the author's own (Project.version), not the repository's counter,
              so it exists only if some save carried it.",
  "detail": { "name": "analytics", "version": "9.9.9" }
}
```

`message` is the message the `DpsError` already carries. Errors in this system are written to
explain what went wrong *and why it is a problem*, and that standard was set for humans, not for
Python callers - discarding it at the HTTP boundary and substituting "Not Found" would waste the
most useful thing the core produces.

### The URL carries a version

Routes are mounted under `/v1`. The document has `schema_version` for its own evolution, but that
versions the payload, not the endpoint set or the status-code contract, and the two will not move
together. A prefix costs one path segment now and is the only thing that makes a breaking change
possible later without breaking every deployed Wizard.

### Everything is async, end to end

The repository is async (ADR-0012) and FastAPI is async, so there is no bridge and no thread pool -
this is why the port was made async before there was an HTTP server to justify it. `dps projects`
in the CLI keeps the single `asyncio.run`, and it stays the only one in the codebase.

Note that validation, recommendation and generation are synchronous CPU-bound calls. They are
declared on `def` handlers, not `async def`, so Starlette runs them in a worker thread rather than
letting them block the event loop.

### Dependencies are injectable

The repository and the registry are supplied through FastAPI's `Depends`, and the app factory
accepts overrides, mirroring the `main(argv, registry=..., repository=...)` seam the CLI already
has. The endpoint tests run against `InMemoryProjectRepository` and an explicit `Registry`, so they
need neither a database nor whatever plugins happen to be installed on the machine running them.

### The OpenAPI schema is committed and checked

`docs/reference/openapi.json` is generated from the app and committed, and a test fails if the
committed copy has drifted from what the code produces - the same arrangement
`project-model.schema.json` has had since M1.

The schema is a published interface. Regenerating it in CI and never looking at it would let an
endpoint's contract change in a commit whose diff shows only Python.

## Alternatives considered

**Operations on stored projects only** (`POST /projects/{name}/validate`). Addressable, cacheable
per version, and no re-upload. Rejected because it inverts the workflow both UIs need: the Wizard
and the Canvas want feedback about a draft, and this shape has no way to express a draft. Making it
work means saving before checking, which either fills an append-only history with keystrokes or
requires a "scratch project" concept that is a draft store with extra steps.

**Both shapes from the start.** Rejected as speculative. It doubles the endpoint surface and its
tests before a client exists to say which one it wants, and the stored variants are a strict
addition afterwards - nothing about shipping the stateless three now makes them harder later.

**A store-only API, deferring the operations to M7.** Tempting, and genuinely the smallest
increment. Rejected because it defers the interesting question rather than answering it: the Wizard
cannot be built against a store that cannot tell it whether the thing being built is valid, so M7
would open by making this decision anyway, with M7's deadline attached.

**Folding the API into `dps-backend`.** Fewer distributions, one less `pyproject.toml`. Rejected
because it makes FastAPI a transitive dependency of anything that talks to the database, and
because "the store" and "the server" have genuinely different reasons to change.

**Bespoke request/response types for projects.** A flatter, screen-shaped project type is easier to
consume in TypeScript. Rejected under ADR-0003: it is a second definition of the model, it will
drift, and the round-trip guarantee that the whole system rests on would stop at the HTTP boundary.
Clients that want a flatter shape can derive it; the server will not.

**GraphQL.** A real fit for a Canvas fetching partial graphs. Rejected for now: the payload is one
small document that clients almost always want whole, and it would introduce a second schema
language next to the JSON Schema the model already publishes.

## Consequences

**M7 can start.** Every capability DPS has is now reachable from a browser, and the Wizard's core
loop - edit, ask if it is valid, show the answer - is three stateless calls against a draft.

**The API is the first component that needs everything.** `dps-api` depends on six of the seven
existing distributions, which makes it the integration point where a breaking change in any of them
surfaces. That is a feature at test time and a cost at review time.

**One error shape, one document shape.** A client writes one error handler and no project
translation layer. The cost is that response bodies carry a full document where a leaner API would
carry an id.

**Stateless operations do not scale to large projects for free.** Every call re-uploads and
re-parses the whole document, and re-runs plugin discovery unless the registry is cached across
requests. The registry is therefore built once at startup, not per request - which means a plugin
installed while the server is running is not seen until it restarts. That is the right trade for a
server and would be the wrong one for a CLI.

**Nothing is authenticated.** Every endpoint is open, including `DELETE`. This is a deliberate
deferral, not an oversight, and it means the server must not be exposed to a network you do not
control. It is recorded in `docs/api/limitations.md` in those words, and no default binds to a
public interface.

**Concurrent saves still cannot conflict.** Two clients saving the same project both succeed and
both get a version; the second does not learn that the first happened. `SELECT ... FOR UPDATE`
keeps the version numbering correct, so nothing is lost or overwritten - but a lost *edit* is
possible, and until compare-and-swap lands the store's answer to "who wins" is "both, in order".

## Future considerations

**Optimistic concurrency.** Compare-and-swap on `version_number` - `If-Match` on the save, `409`
and the current version when it fails. Deferred from this increment because it was scoped out, not
because it is unnecessary; it is the first thing to add once a client can show a conflict to a user.

**Stored-project operation variants.** `POST /v1/projects/{name}/validate` and its siblings, as a
strict addition, once a client demonstrates the re-upload is actually costing something. Their
answers are cacheable per `version_number`, which is the real prize.

**A health endpoint.** `GET /health` that round-trips the database, for M9's Docker-first
deployment to probe. Scoped out here; M9 is where it has a consumer.

**Authentication, and with it a user model.** DPS has no concept of a user anywhere - not in the
model, not in the store. Adding auth means inventing one, which is an ADR of its own and probably a
milestone of its own.

**Streaming generation.** `generate` returns every artifact in one body. A project large enough for
that to hurt would want a stream or an archive, and would reopen whether artifacts belong in a
response at all rather than in the store.

**Reopening this decision.** If the Wizard turns out to save on every edit anyway, the argument for
stateless operations largely evaporates and the stored-project shape becomes the honest one. That
would be a new ADR superseding this one, not an edit to it.
