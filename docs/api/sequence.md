# API - Sequences

What actually happens, in order. Four flows: startup, a stateless operation, a save, and an error.

## Startup

```
dps serve
  |
  |-- resolve the database URL           $DPS_DATABASE_URL, or --database-url
  |     `-- missing? exit 1 with an explanation. Do not start.
  |
  |-- Registry(sources=..., strict=...)  plugin discovery walks the filesystem ONCE
  |
  |-- create_engine(url)                 refuses a URL naming no async driver
  |     `-- opens no connection yet; the pool is lazy
  |
  |-- create_app(repository=SqlAlchemyProjectRepository(engine), registry=registry)
  |     |
  |     |-- Validator(catalog=registry, settings=registry, component_rules=registry)
  |     |-- Recommender(...)
  |     |-- Generator(templates=registry)
  |     `-- register exception handlers, mount /v1
  |
  `-- uvicorn.run(app, host, port)
```

Discovery runs **once**. Every subsequent request uses the same `Registry`, which is why a plugin
installed while the server runs is invisible until it restarts.

Note what startup does *not* do: it does not connect to the database. A server whose database is
down still starts, still serves `/v1/validate`, and returns `503` from the persistence routes. That
is better than refusing to start, because two thirds of the API does not need a database at all.

## `POST /v1/validate` - a stateless operation

```
client                     handler (def, worker thread)          Validator
  |                              |                                   |
  |--- POST {"project": {...}} ->|                                   |
  |                              |                                   |
  |                    project_from_document(body.project)           |
  |                              |                                   |
  |                              |  raises? -> 422 invalid_document  |
  |                              |                                   |
  |                              |------ validate(project) --------->|
  |                              |                                   |-- run every rule
  |                              |                                   |   against RuleContext
  |                              |<---------- ValidationReport ------|
  |                              |                                   |
  |                       report -> ValidateResponse                 |
  |<-------- 200 {issues, valid, summary} ----|                      |
```

Nothing is read from the store and nothing is written to it. The same request repeated a thousand
times leaves the database untouched, which is what makes it safe for a UI to call on every edit.

The handler is `def`, not `async def`. Rule evaluation is synchronous CPU work, so Starlette runs it
in a worker thread rather than parking the event loop for its duration.

`/v1/recommend` is the same shape with one extra step - it validates first, then recommends against
the issues, then verifies each suggestion by applying it to a *derived* project and re-validating.
The derived projects are discarded; the submitted one is immutable and untouched (ADR-0003).

## `POST /v1/recommend/apply` - accepting one

```
client                          handler (def)                    Recommender
  |                                   |                               |
  |-- {project, suggestion_id} ------>|                               |
  |                                   |                               |
  |                     project_from_document(...)                    |
  |                                   |                               |
  |                                   |-- validate + recommend ------>|   rebuild the set
  |                                   |<--------- report -------------|   from THIS draft
  |                                   |                               |
  |                          report.by_id(suggestion_id)              |
  |                                   |                               |
  |                                   |  None? -> 404 unknown_suggestion,
  |                                   |           detail.available = current ids.  STOP.
  |                                   |                               |
  |                          suggestion.apply(project)                |   one Project.with_*
  |                                   |                               |
  |<---- 200 {project: <derived>} ----|                               |
```

The suggestion set is **rebuilt from the submitted draft** rather than trusted from the client.
That is what makes the id safe to accept: it is resolved against a set the server just computed
from the caller's own document, so it cannot name a change the recommender would not have proposed
for exactly this project. There is no token to forge and no state to desynchronise.

Nothing is stored, here either. The client swaps its draft for the returned document and calls
`/v1/validate` to see what changed.

Note the two 404s that look like bugs and are not (ADR-0015): an id from an earlier draft no longer
resolves, and applying the same suggestion twice fails the second time - the first apply closed the
gap, so the second run does not propose it.

## `POST /v1/projects` - a save

```
client            handler (async def)      repository            PostgreSQL
  |                      |                     |                     |
  |-- POST {project} --->|                     |                     |
  |                      |                     |                     |
  |          project_from_document(...)        |                     |
  |                      |                     |                     |
  |                      |--- await save() --->|                     |
  |                      |                     |-- BEGIN ----------->|
  |                      |                     |                     |
  |                      |                     |-- SELECT ... FOR UPDATE
  |                      |                     |   on the project row -> lock held
  |                      |                     |                     |
  |                      |                     |-- SELECT MAX(version_number)
  |                      |                     |   -> 2              |
  |                      |                     |                     |
  |                      |                     |-- INSERT version 3, |
  |                      |                     |   document = project_to_document(project)
  |                      |                     |                     |
  |                      |                     |-- COMMIT ---------->|  lock released
  |                      |<-- ProjectVersionInfo|                     |
  |<-- 201 {version_number: 3} ----|           |                     |
```

The row lock is why two concurrent saves cannot both claim version 3. The second transaction blocks
on the `SELECT ... FOR UPDATE` until the first commits, then reads `MAX` as 3 and inserts 4.

Both saves succeed. Neither is lost - and neither is told about the other, which is the gap
optimistic concurrency will close.

The session is created per request and closed when the request ends; the engine and its pool are
not.

## An error, end to end

```
GET /v1/projects/analytics/versions/99
  |
  |-- handler: await repository.load_version("analytics", 99)
  |     |
  |     `-- no such row -> raise ProjectNotFoundError(name, version_number=99)
  |
  |-- the handler does NOT catch it
  |
  |-- app-level exception handler for ProjectNotFoundError
  |     |
  |     |-- status  = 404
  |     |-- error   = "project_not_found"
  |     |-- message = str(exc)          <- the message the core already wrote
  |     `-- detail  = {"name": ..., "version_number": 99}
  |
  `-- 404 {"error": ..., "message": ..., "detail": ...}
```

The message crosses the boundary intact:

> No version number 99 of project 'analytics' in this repository. Version numbers are assigned by
> the repository and are contiguous from 1; list_versions reports the ones that exist.

That sentence was written once, in `dps.core.errors`, for whoever hit the problem. The HTTP layer
forwards it rather than replacing it with "Not Found" - and because it also forwards `detail`, a
client can branch on `detail.version_number` without parsing the prose.

Handlers catch nothing. A `try`/`except DpsError` in six routes is six chances to forget it in the
seventh, and a forgotten one is a `500` with a stack trace - a worse answer and an information leak
at the same time.

## `POST /v1/generate` - the gate

```
project_from_document
  |
  |-- Validator.validate(project)
  |     |
  |     `-- report.errors ?  --> 422 validation_failed, issues in detail.  STOP.
  |
  |-- Generator.generate(project)
  |     |
  |     `-- no artifacts ?   --> 422 nothing_generated, problems in detail. STOP.
  |
  `-- 200 {artifacts, problems}
```

Two different `422`s, deliberately distinguished by `error`. "Your project is broken" and "no
installed plugin knows how to render your project" have different fixes, and a client that only
sees a status code cannot tell them apart.

Note that a `200` can still carry `problems`: some components rendered, others did not. That is a
partial success and is reported as one.
