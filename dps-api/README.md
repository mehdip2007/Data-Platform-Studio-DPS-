# dps-api

The HTTP API for Data Platform Studio: everything the CLI can do, reachable from a browser, because
M7's Wizard and M8's Canvas cannot call a Python function.

Two surfaces that do not know about each other:

| | | |
|---|---|---|
| **Operations** | `/v1/validate`, `/v1/recommend`, `/v1/recommend/apply`, `/v1/generate` | a project **in the body**, nothing stored |
| **Persistence** | `/v1/projects/...` | save, list, load, delete |

Validation does not read the store, and saving does not validate. That is deliberate: a user
halfway through the Wizard has a draft that exists nowhere but their browser, and the draft is
exactly what they want checked. See ADR-0013.

```bash
export DPS_DATABASE_URL=postgresql+asyncpg://localhost/dps
uv run dps serve
```

```python
from dps.api import create_app

app = create_app()
```

`create_app(repository=..., registry=...)` replaces both dependencies, which is how the endpoint
tests run without a database or installed plugins.

The wire format is the canonical project document - the JSON form of `dps.project.yaml`, described
by the same published schema. There is no API-specific project type, so a document saved by the CLI
is readable here with no translation.

> **Nothing is authenticated.** Every endpoint is open, including `DELETE`. `dps serve` binds
> loopback by default for that reason. Do not expose it to a network you do not control.

See [docs/api/](../docs/api/overview.md).
