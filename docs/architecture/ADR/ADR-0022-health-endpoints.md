# ADR-0022 - Health endpoints: liveness without the database, readiness with it

## Status

Accepted - 2026-12-18.

## Context

The API has had no health endpoint since M6; it was deferred until there was a consumer
(`docs/api/future-work.md`). M9 is that consumer: once DPS runs in a container next to the platform
it deploys, something has to ask "is it up" and "can it do its job", and those are different
questions here.

Two thirds of the API - validate, recommend, generate, technologies - needs no database. The server
deliberately starts and serves those without one (ADR-0012, ADR-0013). A single health check that
round-tripped the database would report a working validator as down.

## Decision

Two endpoints, outside `/v1` because they describe the process, not the API's resources, and are
excluded from the OpenAPI schema:

```
GET /healthz  -> 200 {"status": "ok"}
GET /readyz   -> 200 {"status": "ready",     "checks": {"database": "ok"}}
              -> 503 {"status": "not_ready", "checks": {"database": "<why>"}}
              -> 200 {"status": "ready",     "checks": {"database": "not configured"}}
```

- **`/healthz` (liveness)** never touches anything but the process. If it answers, the process is
  alive.
- **`/readyz` (readiness)** asks the project store whether it can serve - by listing projects, the
  cheapest read the `ProjectRepository` port already offers, so no port method is added. A store
  that fails is `503` with the reason. A server started with no store configured is *ready*: that
  is a supported configuration, and the persistence routes already answer `503 store_unavailable`
  on their own.

Neither endpoint returns anything about projects, plugins or configuration beyond the words above.

The `index.html` fallback (ADR-0018) never shadows them; like `/v1`, they are reserved paths.

## Alternatives considered

- **One `/health` that checks the database.** Simpler, and wrong for a server that is useful without
  one. Rejected.
- **Under `/v1`.** They would be versioned with the API and listed in its schema, though they are
  about the process. Rejected; `/healthz` / `/readyz` is the convention orchestrators expect.
- **A new `ping()` method on `ProjectRepository`.** More precise, but a port change with no second
  user. Rejected while `list_projects()` is cheap.

## Consequences

- `GET /readyz` lists projects. With a very large store that is wasteful; the pagination future
  work would make it cheap again.
- Deployed containers of DPS itself can now carry a real healthcheck.

## Future considerations

- A `ping()` on the port if listing projects becomes expensive.
- Readiness of the plugin registry (a broken plugin is currently a warning, not unreadiness).
