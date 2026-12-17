# AGENTS.md — Agent Workspace Instructions

## Project identity

**Data Platform Studio (DPS)** — an open-source platform composer for data infrastructure.
Users design a data architecture (YAML, a guided Wizard, later a Canvas); DPS validates it, suggests
fixes, and generates runnable artifacts (Docker Compose today).

**Current state:** M0–M8 complete (M7 increment 3 in PR #9; M8 in PR #10 and the `m8-increment-2`
branch, both stacked on PR #9). **M9 (deployment) is in progress** on `m9-deployment`: increment 1
is `dps deploy` / `status` / `teardown` over Docker Compose, CLI only (ADR-0021), and the
`/healthz` / `/readyz` endpoints (ADR-0022). M10–M11 are planned, not started.
`ROADMAP.md` is the authority on milestone status; `AGENT.md` on current state.

## Standing rule: documents before the next phase

**Before writing any code for a new phase, milestone or increment, update these first, in one
docs-only commit:**

1. `ROADMAP.md` — mark the finished phase done; add the new phase with its scope and what is
   deferred.
2. `AGENT.md` — "Current state", "In progress", and any new architectural fact.
3. `AGENTS.md` (this file) and `CLAUDE.md` — current state, layout, new rules.
4. An ADR in `docs/architecture/ADR/` for every architecture change (new API surface, new port, new
   package, new format or boundary), added to the ADR index `README.md` in the same commit.
5. `docs/<module>/` (the six documents), `CHANGELOG.md`, `HANDOFF.md`, and the phase scratchpad
   `HANDOFF-<milestone>-<component>.md`.

Then implement. At the end of the phase, update the same files again to describe what was actually
built. Nobody should have to ask for this — it is part of the work, not a follow-up.

## Must-read files before editing

| Priority | File | Why |
|----------|------|-----|
| 1 | `AGENT.md` | Project constitution — current state, settled rules, dev loop, Definition of Done |
| 2 | `HANDOFF.md` + any `HANDOFF-*.md` | Where the current phase stands, traps, next steps |
| 3 | `docs/architecture/ADR/` | Architecture Decision Records — each settled rule has an ADR |
| 4 | `ROADMAP.md` | Milestone sequence (M0–M11) with status — check before adding features |

## Commands

```bash
uv sync                  # Install Python dependencies
make check               # What Python CI runs (lint + typecheck + test + schema/OpenAPI drift)
make check-frontend      # What frontend CI runs (eslint + tsc + vitest + API-types drift)
make format              # Auto-fix formatting and lint
make schema              # Regenerate committed JSON Schema AND openapi.json
make frontend-api-types  # Regenerate frontend/src/api/openapi.d.ts after an API change
make frontend-build      # Build the Wizard into frontend/dist
make serve               # Build the Wizard and run `dps serve --frontend frontend/dist`
uv run pytest tests/unit/core/test_project.py::TestClass::test_method  # Single test
```

The frontend uses **pnpm 11** (`frontend/`), Node 22+.

## Layout

| Path | Distribution / role |
|---|---|
| `core/` | `dps-core` — the Canonical Project Model, codec, ports. Imports nothing outward |
| `dps-plugin-sdk/` | Manifests, discovery, the `Registry` (implements four core ports) |
| `dps-validation/` | Rule engine: *why* an architecture is invalid |
| `dps-recommendation/` | Verified fix suggestions; the `Advisor` port for M10 |
| `dps-generation/` | Docker Compose via plugin Jinja2 templates |
| `dps-deployment/` | `dps deploy`: validate → generate → check secrets → `docker compose`, behind a `ComposeRunner` port |
| `dps-backend/` | Append-only versioned document store (SQLAlchemy, Alembic) |
| `dps-api/` | FastAPI: stateless operations, persistence, technology catalog, optional Wizard serving |
| `dps-cli/` | The `dps` command |
| `frontend/` | The Wizard (`/wizard`) and the Canvas (`/canvas`, React Flow): Vite + React + TypeScript, Zustand + Immer |
| `plugins/` | Reference plugins: `postgres`, `dbt` |
| `docs/` | ADRs, per-module docs (`docs/<module>/`), generated references |

## Architecture

`UI → API → Core → Project Model → Validation → Recommendation → Artifact Generator → Deployment`

Dependencies point **inward**. Settled rules (do not violate without a new ADR):

1. `core/` imports nothing from outer layers; it declares `Protocol` ports in `dps.core.ports`. (ADR-0001)
2. Core never names a technology. (ADR-0003)
3. The model is immutable; `with_*` derivations re-run invariants.
4. Secrets are references, never values.
5. Derived data is derived — never cache topology.
6. Everything round-trips (YAML/JSON), enforced by property tests. (ADR-0004)
7. PEP 420 namespace package — no `dps/__init__.py` at root. (ADR-0002)
8. `ruff format` only; no `black`. (ADR-0005)
9. The wire format is the canonical document; no API- or frontend-specific project type. (ADR-0013)
10. The frontend never computes a model change or re-implements validation; the server does. (ADR-0015, ADR-0017)
11. The API exposes technologies through the core ports, never a plugin manifest. (ADR-0017)
12. The frontend is Vite + React + TS; no CORS on the API; WCAG 2.1 AA. (ADR-0014, ADR-0018)
13. Canvas positions live in `metadata.canvas`; the core never reads them. (ADR-0019)
14. Canvas and Wizard share one `projectStore`; React Flow is controlled from it, and every pointer
    action has a keyboard path. (ADR-0020)
15. UI the Wizard and Canvas both need is one shared component over the shared stores, never two
    implementations. (ADR-0020)
16. `projectStore.loadDocument` is the only wholesale replacement of the draft and announces it
    (`onReplace`); an ordinary edit also yields a new object, so a replacement cannot be detected
    from the outside.
17. Only the CLI deploys; nothing in `dps-api` runs Docker. The runner uses argument lists, never a
    shell, and DPS never writes or prints a secret value. (ADR-0021)

## Coding conventions

- Python ≥ 3.12, `ruff format` (line-length 100), strict mypy, Google-style docstrings, no
  relative imports, no commented-out code.
- Errors explain *what* and *why*; API errors use the one `{error, message, detail}` body.
- Files stay small — a new concept gets a new module.
- Python tests: `tests/unit/`, `tests/property/`, `tests/integration/`, `tests/contract/`; 90%
  branch floor **per package**.
- Frontend tests: `frontend/tests/`, Vitest + Testing Library. `pnpm test` green does not imply
  `typecheck` green — run `make check-frontend`.

## Known gotchas

- `docs/reference/project-model.schema.json`, `docs/reference/openapi.json`,
  `docs/examples/minimal-lakehouse.yaml` and `frontend/src/api/openapi.d.ts` are **generated but
  committed**. Regenerate (`make schema`, `make frontend-api-types`); never hand-edit.
- Zustand selectors that return a new array/object need `useShallow`, or React loops forever.
- React Flow needs `ResizeObserver`/`DOMMatrixReadOnly` in jsdom (stubbed in `tests/setup.ts`); test
  the store and roles, not pixel positions.
- `vi.restoreAllMocks()` does not reset Zustand stores: a store left with an `error` by one test
  renders a `role="alert"` in the next. Clear every store in `beforeEach`.
- Several files under `docs/architecture/` are stubs; ADRs and `docs/<module>/` are the real docs.
- `.gitignore` ignores Git internals at the root (`/HEAD`, `/refs/`, …) — do not un-ignore.
- `AGENT copy.md` at root is a stray duplicate — ignore it.

## Development loop

Plan → Design → **Document (ROADMAP, AGENT, AGENTS, CLAUDE, ADR, module docs)** → Implement → Lint →
Type Check → Unit Test → Integration Test → Refactor → Update Docs → Update ADR →
Update ROADMAP/CHANGELOG/AGENT/AGENTS/CLAUDE → Review

## Definition of Done

`make check` **and** `make check-frontend` pass, AND all documentation obligations are met:
ADR written if architecture changed, module docs under `docs/<module>/`, ROADMAP / CHANGELOG /
AGENT.md / AGENTS.md / CLAUDE.md / HANDOFF.md updated, no TODOs without an associated issue.
