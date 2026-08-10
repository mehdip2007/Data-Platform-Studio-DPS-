# API - Architecture

## Where it sits

```
                 Wizard (M7)   Canvas (M8)   curl
                       \           |          /
                        \          |         /
                     +---------------------------+
                     |          dps.api          |   <- composition root
                     +---------------------------+
                      /      /        \        \
                     /      /          \        \
        dps.validation  dps.recommendation  dps.generation  dps.backend
                     \      \          /        /
                      \      \        /        /
                     +---------------------------+
                     |          dps.core         |   <- imports nothing outward
                     +---------------------------+
```

`dps.api` is an outer layer under ADR-0001. It depends on six of the seven other distributions and
none of them depend on it. The core still imports nothing.

It is also the **composition root**: the only place that knows how to build a working system out of
the parts. Plugin discovery runs here, the engines are constructed from the resulting `Registry`
here, and the repository is built from `$DPS_DATABASE_URL` here. Route handlers receive finished
objects and do no wiring of their own.

The CLI is the other composition root, and the two are peers. Neither imports the other.

## Why it is its own distribution

`dps-api` is not part of `dps-backend`.

`dps-backend` is a persistence adapter. Folding a web framework into it would make FastAPI,
Starlette, and their transitive dependencies a requirement for every consumer of the store -
starting with the CLI, which needs a database and no HTTP server whatsoever. "The store" and "the
server" also have genuinely different reasons to change.

## Two surfaces, deliberately unconnected

```
routes/
├── operations.py    POST /v1/validate, /v1/recommend, /v1/recommend/apply, /v1/generate
└── projects.py      the /v1/projects CRUD
```

`operations.py` does not import the repository. `projects.py` does not import a `Validator`. This
is not tidiness - it is the decision from ADR-0013 made structural, so that "validate reads the
store" cannot be introduced by accident. If those two modules ever need each other, the ADR is
being reopened.

The operations are pure functions of the submitted document. They read nothing and write nothing,
which is what makes them safe to call on every keystroke of a draft.

## What is built when

| | Built | Why there |
|---|---|---|
| `Registry` (plugin discovery) | **once, at startup** | Discovery walks the filesystem. Per request, that is a syscall storm on every keystroke. |
| `Validator`, `Recommender`, `Generator` | once, at startup | Stateless, and cheap to hold. |
| `AsyncEngine` | once, at startup | It owns a connection pool. Building one per request is a standard way to exhaust a database. |
| `AsyncSession` | **per request** | A session is a unit of work and is not concurrency-safe. |
| `SqlAlchemyProjectRepository` | once, at startup | It holds the session factory, not a session. |

The consequence worth stating: **a plugin installed while the server runs is not seen until it
restarts.** That is the right trade for a server and the wrong one for a CLI, and it is why the two
composition roots differ rather than sharing one.

## Sync handlers for sync work

Validation, recommendation and generation are synchronous and CPU-bound. Their handlers are
declared `def`, not `async def`, so Starlette runs them in a worker thread instead of blocking the
event loop for the duration of a Jinja2 render.

The `/v1/projects` handlers are `async def`, because the repository is async all the way down
(ADR-0012). There is no bridge and no thread pool on that path - which is exactly why the port was
made async in the previous increment, before there was an HTTP server to justify it.

This mixture is not an inconsistency. It is the rule "declare the handler to match the work"
applied honestly in both directions.

## Errors become responses in one place

```python
app.add_exception_handler(ProjectNotFoundError, ...)
app.add_exception_handler(DpsError, ...)
```

Route handlers do not catch `DpsError`. They let it propagate to a registered exception handler
that maps the exception type to a status code and renders the standard error body.

Doing this per route would mean the same `try`/`except` in six places and a seventh route that
forgot it - and a forgotten one returns a `500` with a stack trace, which is both a worse answer
and an information leak.

`ProjectNotFoundError` is both a `DpsError` and a `LookupError`, so two of the registered handlers
could match it. Resolution is by the exception's **MRO**, not by registration order: Starlette
walks `type(exc).__mro__` and takes the first registered match, so the specific handler wins
wherever it is registered.

The one thing that *does* catch is `project_from_body`, and it is a dependency rather than a call
inside each handler - so a route that forgets to handle a malformed document cannot exist.

## Dependency injection, and the test seam

```python
def create_app(*, repository=None, registry=None) -> FastAPI: ...
```

Both are supplied through FastAPI's `Depends`. Passing them explicitly replaces the dependency, so
endpoint tests run against `InMemoryProjectRepository` and an explicit `Registry` and touch no
database and no filesystem.

This mirrors `main(argv, registry=..., repository=...)` in the CLI. One seam, applied the same way
in both composition roots, is a pattern; two different seams would be two things to learn.

## The OpenAPI schema is an artifact, not a side effect

`docs/reference/openapi.json` is generated from the app and **committed**, with a test that fails
when the committed copy has drifted from what the code produces.

This is the arrangement `docs/reference/project-model.schema.json` has had since M1, for the same
reason: the schema is a published interface, and an interface that is regenerated in CI and never
read can change in a commit whose diff shows only Python. Making the drift appear in the diff is
the entire point.

Regenerate with `make schema`; the check is part of `make check`.

## Request flow

```
request
  -> Starlette routing
  -> Depends: repository / registry / engines (already constructed)
  -> handler
       operations:  document -> project_from_document -> engine -> report -> response model
       projects:    document -> project_from_document -> await repository.<method>
  -> exception handler, if a DpsError escaped
  -> response
```

The document crosses the boundary exactly once, in each direction, through the codec the CLI uses.
Nothing in `dps.api` parses a project by hand.
