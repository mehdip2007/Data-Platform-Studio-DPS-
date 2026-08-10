# API - Overview

Everything DPS could do before M6's second increment, it did in a terminal. `dps-api` is the same
capabilities over HTTP, because M7's Wizard and M8's Canvas run in a browser and a browser cannot
call a Python function.

```bash
export DPS_DATABASE_URL=postgresql+asyncpg://localhost/dps
uv run dps serve
```

```
dps: serving on http://127.0.0.1:8000
dps: 2 plugins discovered
dps: interactive docs at http://127.0.0.1:8000/docs
```

## The one thing to understand

There are two surfaces, and they do not know about each other.

| | | |
|---|---|---|
| **Operations** | `/v1/validate`, `/v1/recommend`, `/v1/recommend/apply`, `/v1/generate` | take a project **in the body**, store nothing |
| **Persistence** | `/v1/projects/...` | save, list and load versions |

Validation does not read the store. Saving does not validate. You can validate a project that has
never been saved, and save a project that has never been validated.

That is deliberate (ADR-0013). A user halfway through the Wizard has a draft in the browser that
exists nowhere else, and the draft is exactly what they want checked. An API that could only answer
questions about stored projects would force a save before a question - which either fills an
append-only history with keystrokes, or invents a scratch store to avoid it.

## Asking about a draft

```bash
curl -s localhost:8000/v1/validate \
  -H 'content-type: application/json' \
  -d '{"project": {"schema_version": 1, "name": "analytics", "version": "0.1.0",
       "components": [{"id": "warehouse", "technology": "clickhouse", "category": "warehouse"}]}}'
```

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
    },
    {
      "rule": "deps.warehouse-without-source",
      "severity": "warning",
      "message": "'warehouse' is a warehouse component with no source of data, so nothing loads into it and every query will find it empty",
      "remedy": "Add a transformation or processing component that writes-to it, or connect it to the storage layer it should read from.",
      "components": ["warehouse"],
      "path": ""
    }
  ]
}
```

**That is a `200`.** "Your project has one error" is a successful answer to "is my project valid" -
the status code says whether the question was answered, not whether the answer was welcome. A `4xx`
is reserved for a body that could not be read as a project at all.

`valid` follows the same rule the CLI does: warnings and infos do not make a project invalid, only
errors do.

## Saving one

```bash
curl -s localhost:8000/v1/projects \
  -H 'content-type: application/json' \
  -d @project.json
```

```json
{
  "name": "analytics",
  "version": "0.1.0",
  "version_number": 3,
  "schema_version": 1,
  "created_at": "2026-08-10T09:14:22Z"
}
```

`version` and `version_number` are not the same number and never were - see
[the backend's overview](../backend/overview.md#two-numbers-and-they-are-not-the-same). The API
carries both for the same reason the CLI prints both.

## The wire format is the project file

The `project` in a request body is byte-for-byte the document the codec writes to
`dps.project.yaml`, as JSON: the one
[`project-model.schema.json`](../reference/project-model.schema.json) describes.

There is no API-specific project type, and there will not be one. A second definition of a project
is a second thing to keep in sync, and the round-trip guarantee the whole system rests on
(ADR-0004) would stop at the HTTP boundary. So:

```bash
curl -s localhost:8000/v1/projects/analytics > p.json
curl -s localhost:8000/v1/projects -d @p.json -H 'content-type: application/json'
```

round-trips, and a project saved by `dps projects save` is readable here with no translation.

## Errors say why

```json
{
  "error": "project_not_found",
  "message": "No version '9.9.9' of project 'analytics' in this repository. The version string is the author's own (Project.version), not the repository's counter, so it exists only if some save carried it.",
  "detail": { "name": "analytics", "version": "9.9.9" }
}
```

Every error response has that shape, so a client writes one error path. `message` is the message
the `DpsError` already carried - DPS errors are written to explain what went wrong *and why it is a
problem*, and replacing that with "Not Found" at the HTTP boundary would throw away the most useful
thing the core produces.

## In Python

```python
from dps.api import create_app

app = create_app()
```

```bash
uv run uvicorn --factory dps.api:create_app
```

`create_app` takes optional `repository` and `registry` overrides, the same injection seam
`main(argv, registry=..., repository=...)` gives the CLI. The endpoint tests use it and need
neither a database nor whatever plugins happen to be installed.

## Where to go next

- [architecture.md](architecture.md) - how it is put together, and what it refuses to do
- [api.md](api.md) - every endpoint, every status code
- [sequence.md](sequence.md) - what happens during a validate and a save
- [limitations.md](limitations.md) - what it deliberately does not do (read this before deploying it)
- [future-work.md](future-work.md) - concurrency, auth, and what M7 will ask for
- [ADR-0013](../architecture/ADR/ADR-0013-http-api.md) - the decisions behind all of it
