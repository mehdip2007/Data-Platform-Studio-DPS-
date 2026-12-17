# Canvas - API

The Canvas adds **no endpoints**. It is a second view over the draft the Wizard already builds, and
it reaches the server through the same stores:

| Endpoint | Used for | Through |
|---|---|---|
| `POST /v1/validate` | Issue counts on nodes, issues in the side panel | `useAutoValidate` → `validationStore` |
| `GET /v1/technologies` | Technology suggestions, category on choose | `technologyStore` |
| `GET /v1/technologies/{technology}` | The settings form in the side panel | `technologyStore` |

See [docs/api/api.md](../api/api.md) for the request and response shapes.

## The document it writes

The only new thing on the wire is a key inside the existing free-form `metadata` object
([ADR-0019](../architecture/ADR/ADR-0019-canvas-layout-in-metadata.md)):

```json
{
  "metadata": {
    "canvas": {
      "version": 1,
      "positions": { "warehouse": { "x": 240, "y": 80 } }
    }
  }
}
```

The server stores and returns it unchanged and never reads it. `project-model.schema.json` already
allows any object under `metadata`, so the schema, OpenAPI document and generated types are
unchanged.
