# Wizard - Overview

The Wizard is DPS's front door. A user who is competent in software but new to the data stack
answers a sequence of guided questions, and the Wizard assembles their answers into a Canonical
Project Model document that can be validated, then later generated and deployed.

It is the first surface that is not a terminal. Everything the Wizard can do, it does through the
HTTP API that M6 built — it calls no Python directly.

## The one thing to understand

The Wizard builds a **draft**. That draft lives in the browser, and it has never been saved
anywhere — and that is exactly what the user wants validated. This is the scenario ADR-0013 was
designed for: the operations surface (`/v1/validate`, `/v1/recommend`, `/v1/generate`) takes a
project in the body and stores nothing, so a half-finished architecture can be checked without
committing it to an append-only version history.

## Starting it up

To use it, one process (ADR-0018):

```bash
export DPS_DATABASE_URL=postgresql+asyncpg://localhost/dps
make serve        # builds frontend/dist, then: dps serve --frontend frontend/dist
# open http://127.0.0.1:8000/
```

To work on it, two terminals, so Vite's hot reload applies:

```bash
# Terminal 1: the API
export DPS_DATABASE_URL=postgresql+asyncpg://localhost/dps
uv run dps serve

# Terminal 2: the frontend dev server
cd frontend && pnpm install && pnpm dev
```

```
  VITE v6.0  ready in 340 ms

  ➜  Local:   http://localhost:5173/
  ➜  Network: use --host to expose
```

The dev server proxies `/v1` to `127.0.0.1:8000`, so the browser talks same-origin to the API
with no CORS configuration. See [ADR-0014](../architecture/ADR/ADR-0014-frontend-stack.md).

## The guided loop

```
Project Meta  →  Components  →  Connections  →  Environments  →  Review
                                                                   │
                              ┌────────────────────────────────────┤
                              ▼                                    ▼
                     Validate ──► issues            Fix ──► Generate ──► Save
                        ▲            │                        artifacts   versions
                        └── accept ──┘
```

Each step edits one slice of the project document. The Review step assembles it and is where the
rest of the loop happens.

The draft is **validated as it changes** - a short pause after the last edit, then one request -
and an issue count follows the user through every step, so the teaching loop is not confined to the
last page. The Components step offers the technologies installed on the server and renders each
one's **settings form from its plugin's schema** (ADR-0017).

**Validate** POSTs the draft to `/v1/validate` and renders the issues — each as four separate
fields (rule, severity, message, remedy), because teaching is a product function and the user is
here to learn.

**Fix** asks `/v1/recommend` what would address those issues, and **Accept** posts the draft plus
one suggestion id to `/v1/recommend/apply`, which returns the derived project. The Wizard swaps its
draft for it and re-validates, so the user watches the issue they just read disappear. The
derivation runs in Python — the browser never computes a model change (ADR-0015).

**Generate** POSTs to `/v1/generate` and previews the rendered `docker-compose.yml`. It is disabled
while the project has validation errors, because generation is gated (ADR-0011) and a greyed-out
button that says why teaches more than a 422 does.

**Save** POSTs to `/v1/projects`, and the version history lists what was saved and when. Two
numbers are shown side by side and they are not the same number — see below.

## What the user sees

A validation result in the Review step:

```
✗ technology.unknown                                    ERROR
  no plugin provides technology 'clickhouse', so DPS knows nothing about
  how to configure, validate or generate 'warehouse'
  Fix: Install the 'clickhouse' plugin, add it to a directory on the plugin
  search path, or check the spelling. `dps plugins list` shows what is available.

! deps.warehouse-without-source                        WARNING
  'warehouse' is a warehouse component with no source of data, so nothing
  loads into it and every query will find it empty
  Fix: Add a transformation or processing component that writes-to it, or
  connect it to the storage layer it should read from.
```

The rule id is a code chip. The severity is a label. The message says what is wrong and why it
matters. The remedy says what to do. Four things, kept separate, so the UI can render them
differently — not one paragraph.

## The wire format is the project file

The document the Wizard builds is byte-for-byte the JSON form of `dps.project.yaml`. There is no
Wizard-specific project type, and there will not be one. The same document the API accepts is the
one `dps validate` reads from a file; the one the Wizard POSTs is the one `dps projects save`
stores. A second definition of a project is a second thing to keep in sync, and the round-trip
guarantee the whole system rests on (ADR-0004) would stop at the browser.

## Where to go next

- [architecture.md](architecture.md) — how the Wizard is put together, and what it refuses to do
- [api.md](api.md) — every endpoint the Wizard calls, and the shapes it sends and receives
- [sequence.md](sequence.md) — what happens during a validate, step by step
- [limitations.md](limitations.md) — what the Wizard deliberately does not do yet
- [future-work.md](future-work.md) — generate, persistence, recommendations, and the Canvas
- [ADR-0014](../architecture/ADR/ADR-0014-frontend-stack.md) — the stack decisions behind all of it
