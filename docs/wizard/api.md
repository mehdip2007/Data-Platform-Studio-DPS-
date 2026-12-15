# Wizard - API

The endpoints the Wizard calls, the shapes it sends, and the shapes it receives. Increment 1 uses
one of them (`/v1/validate`); the rest are typed and ready for the increments that follow.

The full OpenAPI specification is [`docs/reference/openapi.json`](../reference/openapi.json). This
page is the Wizard's-eye view of it — the parts the UI actually touches.

## `POST /v1/validate` — the one endpoint increment 1 uses

Validates a draft project. The project is sent **in the body**; nothing is stored. This is the
endpoint the Review step calls when the user clicks **Validate**.

### Request

```
POST /v1/validate
Content-Type: application/json

{
  "project": <canonical project document, as JSON>
}
```

The `project` object is byte-for-byte the JSON form of `dps.project.yaml`. See
[`docs/examples/minimal-lakehouse.yaml`](../examples/minimal-lakehouse.yaml) for a complete
example; the minimum is `schema_version`, `name`, `version`, and a `components` array.

### Response — `200` (the project was understood, here is the verdict)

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

**A project with errors is a `200`.** "Your project has one error" is a successful answer to "is
my project valid." The status code says whether the question was answered, not whether the answer
was welcome. `valid` follows the CLI's rule: warnings and infos do not make a project invalid,
only errors do.

Each `Issue` is four load-bearing fields the UI renders separately:

| Field | Type | Rendered as |
|---|---|---|
| `rule` | `string` (e.g. `"technology.unknown"`) | a code chip |
| `severity` | `"error"` \| `"warning"` \| `"info"` | a color-coded label |
| `message` | `string` | what is wrong, and why it matters |
| `remedy` | `string` | what to do about it |

Plus `components[]` (the ids of the components involved) and `path` (a JSON pointer into the
document, for future highlighting). The Wizard in increment 1 uses the four fields; `components`
and `path` are for later.

### Response — `422` (the document was not a project at all)

```json
{
  "error": "invalid_document",
  "message": "...",
  "detail": [...]
}
```

This means the body could not be parsed as a project document. It is not the same as "the project
has validation errors" — that is a `200`. The Wizard treats this as a bug in its own document
builder, because a draft the UI assembled should always parse.

## The other endpoints

| Method | Path | Increment | What the UI uses it for |
|---|---|---|---|
| GET | `/v1/technologies` | 3 | the installed technologies, offered in the Components step |
| GET | `/v1/technologies/{technology}` | 3 | one technology's settings schema, rendered as a form (ADR-0017) |
| POST | `/v1/recommend/apply` | 2 | accept one suggestion (ADR-0015) |
| POST | `/v1/recommend` | 2 | suggest fixes for the issues found, with an accept/apply UI |
| POST | `/v1/generate` | 2 | render the validated draft into Docker Compose, show the artifacts |
| POST | `/v1/projects` | 2 | save the draft |
| GET | `/v1/projects` | 2 | list saved projects (a "load" screen) |
| GET | `/v1/projects/{name}` | 2 | load the latest version of a project |
| GET | `/v1/projects/{name}/versions` | 2 | version history |
| GET | `/v1/projects/{name}/versions/{version_number}` | 2 | load an exact version (for rollback) |
| DELETE | `/v1/projects/{name}` | 2 | delete a project and all its versions |

The shapes are all in the committed [`openapi.json`](../reference/openapi.json) and, from there,
in the generated `src/api/openapi.d.ts`. The client in `src/api/client.ts` is typed for every
endpoint.

`POST /v1/validate` is also what validate-on-edit calls (increment 3): the same request, sent
automatically after the draft has been still for a short debounce.

## The error body, always

Every non-2xx response has the same shape, regardless of the endpoint:

```json
{
  "error": "project_not_found",
  "message": "...the message the core already wrote...",
  "detail": { ... }
}
```

The Wizard writes one error path that reads `error` (the code string) and branches on it. See
[the API's own documentation](../api/api.md) for the full list of codes and when they apply.

One gotcha for the persistence endpoints: a server started without `$DPS_DATABASE_URL` returns
`503 database_unavailable` from every `/v1/projects` route, even though the operations routes
work fine. The UI should surface that as "save/load is unavailable — the server is running without
a database" rather than a generic error.
