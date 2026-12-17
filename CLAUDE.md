# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository state

Milestones **M0-M8 are complete**. M8 (the Canvas) is a `/canvas` React Flow view over the same draft as the Wizard, with positions in `metadata.canvas` (ADR-0019, ADR-0020); its suggestions, generate and save UI is shared with the Wizard's Review step. M7's last increment added validate on edit, schema-driven component settings over `GET /v1/technologies` (ADR-0017), and serving the built Wizard from `dps serve --frontend` (ADR-0018). M9 (deployment) is in progress: `dps deploy` / `status` / `teardown` run Docker Compose from the CLI only (ADR-0021), and the API gains `/healthz` / `/readyz` (ADR-0022). Nine Python distributions live in one uv workspace, all exposing the `dps` namespace package, plus the `frontend/` Vite + React + TypeScript app:

| Distribution | Package | What it is |
|---|---|---|
| `dps-core` | `dps.core` | The Canonical Project Model, its codec, and the ports |
| `dps-plugin-sdk` | `dps.plugin_sdk` | Manifests, discovery, the `Registry` |
| `dps-validation` | `dps.validation` | Rules that explain *why* an architecture is wrong |
| `dps-recommendation` | `dps.recommendation` | Proposed fixes, verified before they are offered |
| `dps-generation` | `dps.generation` | Docker Compose, from plugin Jinja2 templates |
| `dps-deployment` | `dps.deployment` | `dps deploy`: Docker Compose behind a `ComposeRunner` port, CLI only |
| `dps-backend` | `dps.backend` | The versioned document store for projects |
| `dps-api` | `dps.api` | FastAPI: operations, persistence, technology catalog, optional Wizard serving |
| `dps-cli` | `dps.cli` | The `dps` command |
| `frontend/` (pnpm) | — | The Wizard and the Canvas: Vite + React + TS, Zustand + Immer, React Flow (ADR-0014, ADR-0020) |

`templates/` and `deployments/` are empty placeholders. Do not build against them, and do not tell the user they exist.

**What does not exist yet:** Canvas auto-layout and viewport persistence, deploying from the API or UIs, Helm, the AI copilot behind M4's `Advisor` port (M10), reverse engineering (M11), authentication of any kind.

`AGENT.md` is the authority on current state and is updated at the end of every milestone. If this file and `AGENT.md` disagree, `AGENT.md` is right and this one is stale.

Most files under `docs/architecture/` are still one- or two-line stubs. The exceptions are `04-project-model.md`, `05-validation-engine.md`, the ADRs, and the per-module documentation under `docs/<module>/`, which are real. Treat the remaining stubs as a table of contents for decisions still to be made, and expect to write an ADR (or ask) rather than infer a specification that was never written down.

## Commands

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
```

```bash
make check
```

`make check` is exactly what CI runs: `ruff format --check`, `ruff check`, `mypy` (strict), `pytest` with branch coverage, and a check that the committed JSON Schema still matches the model.

Individual targets: `make format`, `make lint`, `make typecheck`, `make test`, `make schema` (regenerates both the project-model JSON Schema and `openapi.json`).

Frontend (pnpm 11, Node 22+): `make check-frontend` is its `make check`. After any API change run `make schema` then `make frontend-api-types` — both generated files are committed and drift-checked. `make serve` builds the Wizard and runs `dps serve --frontend frontend/dist`.

Run a single test:

```bash
uv run pytest tests/unit/core/test_project.py::TestDerivations::test_with_component_revalidates
```

Run one file: `uv run pytest tests/unit/core/test_graph.py -v`

**Formatting is `ruff format`. `black` is not used**, despite the charter naming both — running two formatters over the same files is a standing source of CI churn. This is recorded in ADR-0005; do not reintroduce black.

## Architecture

The pipeline the whole system is organized around:

```
UI -> API -> Core -> Project Model -> Validation -> Recommendation -> Artifact Generator -> Deployment
```

The load-bearing idea is the **Canonical Project Model**: a single source of truth that every generator reads from. Validation, recommendation, artifact generation and deployment are all consumers of it, and the two planned UIs (Wizard and Canvas) are two front-ends over the same model. When adding a feature, the question to answer first is what it adds to or reads from the project model — not which UI surfaces it.

Each supported technology is an **isolated plugin** carrying its own metadata, templates, validation rules and docs, so adding a technology never means editing the core. Artifact generation will be Jinja2-based; deployment is incremental and Docker-first; the recommendation engine is planned as a hybrid of AI and deterministic rules.

### Rules that are settled and must not be violated

Each is recorded in an ADR. Changing any of them requires a new ADR, not a code change.

1. **`core/` imports nothing from `backend/`, `frontend/` or `plugins/`.** Where the core needs something an outer layer owns, it declares a `typing.Protocol` in `dps.core.ports` and the outer layer implements it. (ADR-0001)
2. **The core never names a technology.** `Component.technology` is a plugin id the core does not interpret; `Component.settings` is data the core does not read. Its schema belongs to the owning plugin, reached through `SettingsSchemaResolver`. (ADR-0003)
3. **The model is immutable.** Editing derives a new `Project` through a `with_*` method, which re-runs every invariant. Never add a mutating method or a setter.
4. **Secrets are references, never values.** `SecretRef` has no value field and must not gain one — a project file is meant to be committed.
5. **Derived data is derived.** `Project.graph` is rebuilt on each access. Do not cache topology onto the model.
6. **Everything round-trips.** Anything the model accepts must survive a project-file round-trip unchanged. Enforced by a hypothesis property test. This is why the model rejects control characters that YAML would silently rewrite. (ADR-0004)
7. **`dps` is a PEP 420 namespace package.** There is deliberately no `core/src/dps/__init__.py`. Adding one would silently shadow every future `dps.*` distribution. (ADR-0002)
8. **The wire format is the canonical document.** No API- or frontend-specific project type. (ADR-0013)
9. **The frontend never computes a model change and never re-implements validation.** Suggestions are applied by `POST /v1/recommend/apply`; settings schemas are fetched to *render* a form, and the server's `settings.schema` rule validates. (ADR-0015, ADR-0017)
10. **The API exposes technologies through the core ports, never a plugin manifest.** (ADR-0017)
11. **No CORS on the API.** In dev the Vite proxy makes requests same-origin; in production `dps serve --frontend` serves the bundle from the API's own origin, and never shadows `/v1`. (ADR-0014, ADR-0018)
12. **Only the CLI deploys.** Nothing in `dps-api` starts, stops or inspects a container; the runner passes argument lists, never a shell; DPS never writes or prints a secret value. (ADR-0021)

### Where things live

```
core/src/dps/core/
├── errors.py            every error, each explaining *why*
├── issues.py            Issue and Severity — one vocabulary, shared by every layer
├── model/               base, primitives, enums, resources, secrets,
│                        component, connection, environment, project, graph
├── ports/               Protocols the outer layers implement
└── serialization/       codec (YAML/JSON), schema (JSON Schema), migrations
```

There are six ports, all declared by the core and implemented outward. The `Registry` satisfies four of them structurally without the core ever naming it:

| Port | Implemented by | Since |
|---|---|---|
| `SettingsSchemaResolver` | `Registry` | M2 |
| `TechnologyCatalog` | `Registry` | M2 |
| `ComponentRuleProvider` | `Registry` | M3 |
| `Advisor` | M10's AI copilot (reserved) | M4 |
| `TemplateProvider` | `Registry` | M5 |
| `ProjectRepository` | `dps-backend` | M6 |

`ProjectRepository` is the only **async** port. The others are synchronous queries; that one is why `dps projects` has an `asyncio.run` in the CLI.

Import from `dps.core.model` and `dps.core.serialization` — the module split keeps files reviewable, but the package boundaries are the API.

Files are kept small on purpose (no god modules). A new concept gets a new module.

## Working conventions

`AGENT.md` is the project's constitution and takes precedence over general habits. Read it first; its "Current state" section is the fastest way to recover context on what exists.

- **Documentation-first.** Design and document before implementing. Definition of Done includes documentation, tests and review — not just working code. Every milestone updates `README.md`, `ROADMAP.md`, `CHANGELOG.md` and `AGENT.md`.
- **Every module gets six documents** under `docs/<module>/`: `overview.md`, `architecture.md`, `api.md`, `sequence.md`, `limitations.md`, `future-work.md`. See `docs/project-model/` for the worked example.
- **ADR required for architecture changes.** New file in `docs/architecture/ADR/` named `ADR-NNNN-slug.md`, following the Status / Context / Decision / Alternatives considered / Consequences / Future considerations shape, and added to the ADR `README.md` index in the same commit. Superseding an ADR means writing a new one, never editing the old.
- **Errors explain why.** Every error in `dps.core.errors` carries structured attributes and a message that says what went wrong *and* why it is a problem. Match that standard.
- **Documents before code.** A milestone updates `docs/<module>/`, `ROADMAP.md`, `AGENT.md`, `HANDOFF.md` and `CHANGELOG.md` *before* its implementation, not as a trailing commit. Writing the design in prose while it is still cheap to change is the point; documents written afterwards only describe whatever got built.

`ROADMAP.md` sequences M0 through M11 and records which are done. Check where a request falls before building something that depends on a milestone that has not happened yet. **M8 is done; M9 (deployment) is in progress** - see ADR-0021, ADR-0022 and `docs/deployment/`.

### Standing rule: update the living documents before the next phase

Before writing code for any new phase, milestone or increment — without being asked — make a docs-only commit that updates `ROADMAP.md` (finished phase marked done, new phase scoped), `AGENT.md` (current state, in progress), `AGENTS.md` and this file (current state, layout, new rules), an ADR for every architecture change (plus the ADR index), and the module's `docs/<module>/`, `CHANGELOG.md`, `HANDOFF.md` and the `HANDOFF-<milestone>-<component>.md` scratchpad. Update them again when the phase finishes. Full checklist in `AGENTS.md`.

`HANDOFF.md` is the fast-moving complement to `AGENT.md`: where things stand right now, what was decided mid-implementation, and what is unverified. Read it after `AGENT.md`.

## Housekeeping

`.gitignore` ignores `/HEAD`, `/config`, `/description`, `/hooks/`, `/info/`, `/logs/`, `/objects/`, and `/refs/` at the repo root. These are Git internals that were once dumped into the working tree; the entries exist to prevent a copy of `.git`'s contents from being committed at the root again. If files with those names appear at the repo root, they are almost certainly that mistake recurring — do not "un-ignore" them, and do not add real project files at those paths.

`docs/reference/project-model.schema.json` and `docs/examples/minimal-lakehouse.yaml` are generated but committed. Both are checked by tests, so edit the model and regenerate rather than editing them by hand.

`ruff format` also formats Python code blocks **inside Markdown**. A docs change with a `python` fence has to be formatted like source, or `make lint` fails.

Tests that need a database (`tests/integration/test_backend_repository.py`) skip unless `$DPS_DATABASE_URL` is set; CI provides a `postgres:16` service. The repository's behavioural contract lives in `tests/contract/project_repository.py` and runs against every implementation — add to it there, not to one implementation's test file.
