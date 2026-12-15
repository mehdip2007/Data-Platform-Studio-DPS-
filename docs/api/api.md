# API - Reference

Everything is mounted under `/v1`. The machine-readable version of this page is
[`docs/reference/openapi.json`](../reference/openapi.json), which is generated from the app and
CI-checked for drift; interactive docs are at `/docs` on a running server.

## Operations

Each takes the same body and stores nothing.

```json
{ "project": { "schema_version": 1, "name": "analytics", "components": [] } }
```

`project` is the canonical document - the JSON form of `dps.project.yaml`, described by
[`project-model.schema.json`](../reference/project-model.schema.json).

### `POST /v1/validate`

```json
{
  "project": "analytics",
  "valid": false,
  "summary": "1 error, 1 warning",
  "issues": [
    {
      "rule": "technology.unknown",
      "severity": "error",
      "message": "no plugin provides technology 'clickhouse', so DPS knows nothing about how to configure, validate or generate 'warehouse'",
      "remedy": "Install the 'clickhouse' plugin, add it to a directory on the plugin search path, or check the spelling. `dps plugins list` shows what is available.",
      "components": ["warehouse"],
      "path": ""
    }
  ]
}
```

`path` is a dotted path within a component's settings when the issue is about one field, and empty
otherwise. `components` is empty for a project-level issue and may name more than one.

`200` whether or not the project is valid. `valid` is `false` when there is at least one issue of
severity `error`; warnings and infos do not make a project invalid, matching
`ValidationReport.is_valid`.

`issues` is in the order the rules produced them. Clients that want them grouped by component
should group them - the server does not impose a grouping, because the CLI's grouping and a
Canvas's are different.

### `POST /v1/recommend`

```json
{
  "project": "analytics",
  "summary": "2 suggestions",
  "suggestions": [
    {
      "id": "recommend.connect-warehouse-source:models:writes-to:warehouse",
      "rule": "recommend.connect-warehouse-source",
      "summary": "Connect 'models' to 'warehouse' (writes-to), addressing 'deps.warehouse-without-source'.",
      "components": ["models", "warehouse"]
    }
  ],
  "rejected": []
}
```

The recommender validates first and recommends against the resulting issues, so the caller does not
have to make two calls. Every suggestion offered has already been verified by applying it and
re-validating (ADR-0010) - `rejected` is what failed that check, reported rather than hidden so a
rule author can see their rule misfiring.

A suggestion is four display fields. The change it describes is **not** in it - to apply one, post
it back to `/v1/recommend/apply` with the draft (ADR-0015).

### `POST /v1/recommend/apply`

```json
{ "project": <document>, "suggestion_id": "recommend.connect-warehouse-source:models:writes-to:warehouse" }
```

```json
{ "project": <derived document> }
```

Stateless like the rest of this surface: the server rebuilds the suggestion set from the submitted
draft, looks the id up in it, applies it, and returns the result. It stores nothing. The id is not
a capability - it is resolved against a set the server just computed from the caller's own
document, so it cannot name a change the recommender would not have proposed for exactly this
draft.

The client swaps its draft for the returned document and calls `/v1/validate` to see the new issue
list.

An id that is not in a fresh run is a `404`:

```json
{
  "error": "unknown_suggestion",
  "message": "No suggestion '...' for this project. Suggestion ids are computed from the project they are proposed for, so one taken from an earlier draft will not be found after the draft changes. Call /v1/recommend again to get the current set.",
  "detail": { "suggestion_id": "...", "available": ["..."] }
}
```

That is the stale-UI case, and it is ordinary rather than exceptional: the user takes a suggestion,
edits something else, then clicks Accept. `detail.available` is there so a client can refresh in
place.

**Applying the same suggestion twice is a `404`, and that is correct** - the first apply closes the
gap it addressed, so the next run does not propose it. Treating it as idempotent would mean
pretending a fix already in place is still available.

### `POST /v1/generate`

```json
{
  "project": "analytics",
  "artifacts": { "docker-compose.yml": "services:\n  warehouse:\n    image: ..." },
  "problems": [ { "component_id": "custom-thing", "message": "No template for technology 'x'." } ]
}
```

Artifacts are returned in the body as a path-to-content mapping. Nothing is written to disk - the
server has no output directory and no business choosing one on the client's machine.

Generation is gated on validation (ADR-0011). A project with validation errors is a `422` carrying
the issues, not an empty `200`:

```json
{
  "error": "validation_failed",
  "message": "Cannot generate from a project with validation errors.",
  "detail": { "issues": [ ... ] }
}
```

A project that validates cleanly but produces no artifacts - no installed plugin had a template for
any of its technologies - is also a `422`, carrying `problems`. An empty `200` would look like
success.

## Technologies

Read-only and stateless, like the operations. What is installed on *this server*, seen through the
core's `TechnologyCatalog` and `SettingsSchemaResolver` ports - never a plugin manifest
([ADR-0017](../architecture/ADR/ADR-0017-technology-catalog-over-http.md)). The set is fixed when
the server starts.

### `GET /v1/technologies`

```json
{
  "technologies": [
    { "technology": "dbt", "category": "transformation", "profile": null, "has_settings_schema": true },
    { "technology": "postgres", "category": "storage", "profile": "oltp", "has_settings_schema": true }
  ]
}
```

Sorted by name. An empty list when no plugins are installed - "nothing installed" is an answer.

### `GET /v1/technologies/{technology}`

```json
{
  "technology": "postgres",
  "category": "storage",
  "profile": "oltp",
  "settings_schema": { "type": "object", "properties": { "max_connections": { "type": "integer" } } }
}
```

`settings_schema` is the plugin's JSON Schema as shipped, or `null` when the plugin declares none.
It is for rendering a form; validating settings is still `/v1/validate`'s job (`settings.schema`).

`404 unknown_technology` when nothing provides it, with `detail.available` listing what does.

## Projects

### `POST /v1/projects`

Body is the same `{"project": ...}`. Always appends; there is no update.

`201`, with the new version:

```json
{
  "name": "analytics",
  "version": "0.1.0",
  "version_number": 3,
  "schema_version": 1,
  "created_at": "2026-08-10T09:14:22Z"
}
```

### `GET /v1/projects`

```json
{
  "projects": [
    { "name": "analytics", "latest_version": "0.3.0", "version_count": 3,
      "last_modified": "2026-08-10T09:14:22Z" }
  ]
}
```

Ordered by name. An empty repository is `200` with `[]`, not a `404` - "nothing stored yet" is an
answer.

### `GET /v1/projects/{name}`

The newest version, as `{"project": <document>}`. Feed it straight back to `POST /v1/projects` or
`POST /v1/validate` unchanged.

`?version=0.1.0` narrows to the newest version carrying that author string. It is **not** an exact
address - the author's version string is not unique, and three saves may all say `0.1.0`.

### `GET /v1/projects/{name}/versions`

```json
{
  "name": "analytics",
  "versions": [
    { "version_number": 3, "version": "0.3.0", "schema_version": 1,
      "created_at": "2026-08-10T09:14:22Z" }
  ]
}
```

Newest first.

### `GET /v1/projects/{name}/versions/{version_number}`

The exact address, and the one to use for anything that has to be reproducible. Rollback is this
call followed by `POST /v1/projects`, which appends rather than destroys.

### `DELETE /v1/projects/{name}`

`204`. Removes the project and **its entire history**. There is no soft delete and no undo.

## Status codes

| Code | When |
|---|---|
| `200` | A report or a project was produced. Including a report full of errors. |
| `201` | A version was saved. |
| `204` | A project was deleted. |
| `404` | No such project, or no such version. |
| `422` | The body is not a valid project document, or generation is blocked. |
| `503` | The database is unreachable. The request was fine; the server is not. |

## The error body

Every non-2xx response, without exception:

```json
{
  "error": "project_not_found",
  "message": "No version '9.9.9' of project 'analytics' in this repository. The version string is the author's own (Project.version), not the repository's counter, so it exists only if some save carried it.",
  "detail": { "name": "analytics", "version": "9.9.9" }
}
```

| `error` | Code | Raised by |
|---|---|---|
| `project_not_found` | `404` | `ProjectNotFoundError` |
| `unknown_suggestion` | `404` | `/v1/recommend/apply`, when the id is not in a fresh run |
| `invalid_document` | `422` | The codec, on a body that is not a project |
| `validation_failed` | `422` | `/v1/generate` on a project with errors |
| `nothing_generated` | `422` | `/v1/generate` when no plugin had a template |
| `database_unavailable` | `503` | The engine, on a connection failure |

`message` is the message the underlying `DpsError` carries, unmodified. `detail` carries that
error's structured attributes, so a client can branch on data rather than parse prose.

## `dps serve`

```bash
uv run dps serve [--host HOST] [--port PORT] [--reload] [--frontend DIR]
```

| Flag | Default | |
|---|---|---|
| `--host` | `127.0.0.1` | **Loopback.** Nothing is authenticated; see [limitations](limitations.md). |
| `--port` | `8000` | |
| `--reload` | off | Development only. Refused together with `--frontend`. |
| `--frontend` | `$DPS_FRONTEND_DIR`, else off | Serve the built Wizard (`make frontend-build` output) from the same origin. Must contain `index.html`. See [ADR-0018](../architecture/ADR/ADR-0018-serving-the-built-wizard.md). |

With `--frontend`, `/v1/...` is still the API (an unknown `/v1` path is a JSON 404), and every other
path is a file from the bundle or, failing that, `index.html` so the Wizard's routes deep-link.

Needs `$DPS_DATABASE_URL` or `--database-url`, like every other command that touches the store. It
exits `1` with an explanation rather than starting a server whose every persistence route would
`503`.

The plugin discovery flags (`--plugin-path`, `--strict-plugins`) work here too, and are read once at
startup.

## Python

```python
from dps.api import create_app
```

| Name | |
|---|---|
| `create_app(*, repository=None, registry=None, frontend_dir=None)` | The app factory. `repository` and `registry` are the test seam; `frontend_dir` serves a built Wizard (ADR-0018). |

```python
from fastapi.testclient import TestClient
from dps.core.ports import InMemoryProjectRepository

client = TestClient(create_app(repository=InMemoryProjectRepository(), registry=my_registry))
```

Passing `repository` replaces the dependency entirely, so no database URL is read and no connection
is attempted.
