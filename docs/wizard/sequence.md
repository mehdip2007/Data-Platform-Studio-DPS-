# Wizard - Sequences

What actually happens, in order. Three flows: a field edit, a validate, and an error.

## A field edit (no network)

```
user types in a field (e.g. component id)
  |
  |-- onChange handler
  |     |
  |     `-- projectStore.updateComponent(index, { id: value })
  |           |
  |           `-- Immer draft: state.components[index].id = value
  |
  |-- React re-renders the step
  |
  `-- the draft in the store is updated. No request is made.
```

Editing the form never touches the network. The store is the single source of truth for the draft,
and it lives entirely in the browser. Validation is an explicit action (the **Validate** button on
the Review step), not a keystroke-time request — because a round trip per keystroke would flood
the API and an append-only store is not the place for a draft anyway.

## Clicking Validate

```
ReviewStep
  |
  |-- user clicks "Validate"
  |
  |-- validationStore.validate(projectStore.toDocument())
  |     |
  |     |-- validationStore.loading = true
  |     |
  |     |-- api/client.ts: POST /v1/validate { project: <document> }
  |     |     |
  |     |     `-- fetch("/v1/validate", ...)   (Vite proxy -> 127.0.0.1:8000)
  |     |
  |     |-- FastAPI: project_from_document -> Validator.validate -> ValidationReport
  |     |
  |     |-- 200 { project, valid, summary, issues[] }
  |     |
  |     `-- validationStore.report = response
  |
  |-- React re-renders the IssueList below the Validate button
  |     |
  |     `-- one IssueCard per issue, grouped by severity (errors, then warnings)
  |
  `-- validationStore.loading = false
```

The document crosses the boundary once. The store's `toDocument()` produces the canonical shape;
the API consumes it; the report comes back. Nothing is saved.

The user reads the issues, navigates back to the relevant step (Components, Connections, etc.),
fixes what the remedy suggested, returns to Review, and validates again. That loop — **edit →
validate → read the remedy → edit** — is the core teaching interaction. A beginner learns the
domain from the four fields of each issue, one at a time.

## The shape the store produces

```
projectStore.toDocument()
  |
  `-- {
        schema_version: 1,
        name: "analytics",
        display_name: "Analytics Platform",
        description: "...",
        version: "0.1.0",
        components: [
          { id: "warehouse", technology: "clickhouse", category: "warehouse",
            display_name: "Warehouse", description: "..." },
          ...
        ],
        connections: [
          { source: "dbt", target: "warehouse", role: "writes-to" },
          ...
        ],
        environments: [
          { name: "local", kind: "local", variables: { LOG_LEVEL: "debug" } },
          ...
        ]
      }
```

This is the JSON form of `dps.project.yaml`, byte-for-byte. The same shape the API accepts is the
shape `dps validate` reads from a file and the shape `dps projects save` stores. There is no
translation layer in the Wizard — `toDocument()` is the draft, directly.

## An error from the API

```
POST /v1/validate
  |
  |-- the document is malformed (a bug in the Wizard's own builder)
  |
  |-- 422 { "error": "invalid_document", "message": "...", "detail": [...] }
  |
  |-- api/client.ts throws an ApiError carrying the body
  |
  |-- validationStore catches it, sets error state
  |
  `-- ReviewStep renders: "The server could not read this project. This is a bug
                            in the Wizard — please report it."
```

A `422 invalid_document` means the Wizard produced a document the server could not parse as a
project at all. That is not the same as "the project has validation errors" (that is a `200` with
`valid: false`). A malformed document from the Wizard is a bug in the Wizard, and the UI says so
honestly rather than blaming the user's input.

## Network failure (server not running)

```
POST /v1/validate
  |
  |-- fetch rejects (no server on :8000)
  |
  |-- api/client.ts throws a NetworkError
  |
  `-- ReviewStep renders: "Could not reach the DPS API. Is `dps serve` running
                            on http://127.0.0.1:8000?"
```

The most common cause is the API server not being started. The error names the exact command and
URL, because the two-terminal workflow (API + frontend) is new to DPS and the user needs to know
both halves must be running.

## Validate on edit (increment 3)

```
user edits a field
  -> projectStore updates the draft
  -> useAutoValidate sees a new draft object
       -> clears suggestions and generated artifacts (they describe the old draft)
       -> restarts a 600 ms timer
  -> timer fires
  -> validationStore.validate(draft)        request #n
       ...user keeps typing, request #n+1 is sent later...
  -> response #n arrives after #n+1 was sent
       -> discarded: only the newest request may write the report
```

Nothing is sent for a draft with no name or no components - the answer would be the same two
issues on every keystroke of the first step.

## Choosing a technology and filling in its settings (increment 3)

```
Components step mounts
  -> technologyStore.fetchAll()           GET /v1/technologies (once per session)
  -> Technology field offers the installed ones; free text still allowed
user picks "postgres"
  -> category set from the catalog entry
  -> technologyStore.fetchSchema("postgres")   GET /v1/technologies/postgres (cached)
  -> SettingsForm renders one input per schema property
user sets max_connections = 0
  -> projectStore.settings.max_connections = 0
  -> validate on edit -> settings.schema issue: "0 is less than the minimum of 1"
```

The form never says the value is wrong itself; the server does (ADR-0017).
