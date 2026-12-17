# AGENT.md

## Mission

Data Platform Studio (DPS) AI Constitution. This file takes precedence over general habits. It is
updated at the end of every milestone and is the fastest way to recover context.

---

## Current state

| | |
|---|---|
| **Architecture version** | 0.2.0 |
| **Current phase** | M9 - deployment. Increment 1 built (`dps deploy` / `status` / `teardown`, `/healthz` / `/readyz`; ADR-0021, ADR-0022); next is waiting for health or deployment history |
| **Last completed** | M8 - the Canvas (React Flow over the shared draft; ADR-0019, ADR-0020) |
| **Known technical debt** | None |

### Completed modules

- ✅ **Governance** (M0) - repository structure, ADR process, uv workspace, ruff, strict mypy,
  pytest with a coverage floor, `make check`, pre-commit, GitHub Actions on Python 3.12 and 3.13.
- ✅ **Canonical Project Model** (M1) - `dps-core`. Immutable, strictly typed, technology-agnostic.
  Canonical YAML format with deterministic output and schema versioning. Derived topology view.
  Generated, CI-enforced JSON Schema. `SettingsSchemaResolver` port for M2.
  211 tests, 100% branch coverage.
- ✅ **Plugin SDK** (M2) - `dps-plugin-sdk` (manifest, discovery, registry) and `dps-cli` (the `dps`
  command). A plugin is a directory with a `plugin.yaml` manifest, discoverable from filesystem or
  entry points. The registry implements `SettingsSchemaResolver` (real validation via JSON Schema)
  and the new `TechnologyCatalog` port. Conflict resolution is filesystem-wins-loud;
  `--strict-plugins` for CI. `python_module` (`PluginRules`) reserved for M3.
  `StackCategory` gained `DATA_QUALITY` (ADR-0007). The reference plugin is `plugins/postgres`.
  345 tests, 98% branch coverage, enforced per package.
- ✅ **Validation Engine** (M3) - `dps-validation`, depending on `dps-core` only. Eleven rules
  over structure, layers, ports, technologies and settings, plus whatever plugins contribute.
  `dps validate`. Capability modules (`python_module`) are loaded, so a plugin's own rules
  run - `plugins/dbt` is the reference. `Issue` is now one vocabulary shared by every layer.
  510 tests, 99% branch coverage.
- ✅ **Recommendation Engine** (M4) - `dps-recommendation`, depending on `dps-core` and
  `dps-validation`. A deterministic recommender that turns a `ValidationReport`'s issues into
  proposed fixes: `Suggestion` wraps exactly one `Project.with_*` derivation (ADR-0010), verified
  by applying it and re-validating the candidate - a suggestion that would introduce a new error
  is rejected, never silently offered. `ConnectExistingCounterpart` answers all seven `deps.*`
  gaps by wiring an *existing* component in; `SuggestKnownTechnology` swaps an unknown technology
  for an installed one in the same category. `dps recommend [FILE]`, `--accept ID` to apply and
  save. `Advisor` is the port M10's AI copilot implements - its output goes through the same
  verify-by-validating gate as a deterministic rule's. 592 tests total, coverage floor enforced
  per package.
- ✅ **Artifact Generator** (M5) - `dps-generation`, depending on `dps-core` only. Renders a
  validated `Project` into Docker Compose via Jinja2 plugin templates. The `TemplateProvider` port
  (the fourth the `Registry` implements structurally) is the seam. A plugin template renders only
  the technology-specific fragment; the engine owns `ports`, `volumes`, secret placeholders,
  `deploy.resources`, and `depends_on`, silently overwriting anything a template sets under those
  keys. Output is wholesale overwrite into `-o DIR`; `dps generate` is gated on validation (errors
  block generation, no bypass). The postgres reference template is the exemplar.
  `StackCategory.DATA_QUALITY` was added in M2's prep (ADR-0007).
  See ADR-0011.
- ✅ **Backend** (M6) - persistence and the HTTP API, in two increments.
  **Increment 1 - persistence** (`dps-backend`, depending on `dps-core` only): projects are
  persisted as a **document store** - each version is the canonical JSON document the codec already
  writes to a file, in one JSONB column. No components table, no connections table - a second
  mapping would be the second representation of one fact that ADR-0003 rejects. Storage is
  append-only, so rollback is "load version N, save it" rather than a destructive operation.
  `ProjectRepository` in `dps.core.ports.projects` is the core's **first async port**;
  `InMemoryProjectRepository` is its default and test double. It carries two loads because the
  author's version string is deliberately not unique and the repository's counter is:
  `load(name, version)` takes the newest match, `load_version(name, n)` is the exact address that
  rollback needs. `dps projects save|list|versions|load|delete`. Column types are dialect-portable
  so the one behavioural contract runs against SQLite in-process as well as PostgreSQL in CI.
  See ADR-0012.
  **Increment 2 - the HTTP API** (`dps-api`, depending on `dps-core`, `dps-plugin-sdk`,
  `dps-validation`, `dps-recommendation`, `dps-generation` and `dps-backend`): FastAPI over the
  `ProjectRepository` and the three engines, in `dps-api/` - deliberately not folded into
  `dps-backend`, which would make FastAPI a transitive dependency of everything that talks to the
  database. Two surfaces that do not know about each other: `/v1/validate`, `/v1/recommend`,
  `/v1/generate` take a project **in the body** and store nothing (a draft in a browser is exactly
  what a user wants checked); `/v1/projects/...` saves, lists, loads and deletes and does not
  validate (work in progress is exactly what someone wants to store). The wire format is the
  canonical document - no API-specific project type (ADR-0003). One error body shape for every
  non-2xx, forwarding the message the core already wrote. `dps serve` binds loopback by default.
  A committed OpenAPI schema with a drift check, like the project-model schema. 807 tests, 98%
  coverage, enforced per package. See ADR-0013 and `docs/api/`.

### Not yet built

Deployment (M9, in progress: CLI-only, Docker Compose), the AI copilot itself (M10, behind the `Advisor` port M4 already
declares), reverse engineering (M11), and authentication. The Wizard (M7) is complete.

Do not tell a user that any of these exists, and do not build against a milestone that has not
happened.

---

## Core principles

- Clean Architecture; dependencies point inward toward the project model
- Modular plugin-first design; adding a technology never means editing the core
- Canonical Project Model as the single source of truth - nothing bypasses it
- Documentation-first development
- ADR required for architecture changes; never change architecture silently
- Test before merge
- Update README, ROADMAP, CHANGELOG and AGENT after each milestone

---

## Architectural facts a contributor must not violate

These are settled and recorded. Changing any of them requires a new ADR.

1. **`core/` imports nothing from `backend/`, `frontend/` or `plugins/`.**
   Where the core needs something an outer layer owns, it declares a Protocol in
   `dps.core.ports` and the outer layer implements it. ([ADR-0001](docs/architecture/ADR/ADR-0001-clean-architecture.md))
2. **The core never names a technology.** `Component.technology` is a plugin reference the core
   does not interpret; `Component.settings` is data the core does not read.
   ([ADR-0003](docs/architecture/ADR/ADR-0003-canonical-project-model.md))
3. **The model is immutable.** Editing derives a new `Project` via `with_*`, which re-runs every
   invariant. Never add a mutating method.
4. **Secrets are references, never values.** `SecretRef` has no value field, and it must not gain
   one.
5. **Derived data is derived.** `Project.graph` is rebuilt on each access. Do not cache topology
   onto the model.
6. **Everything round-trips.** Anything the model accepts must survive a project-file round-trip
   unchanged. This is a property test, not an aspiration.
   ([ADR-0004](docs/architecture/ADR/ADR-0004-serialization-and-schema-versioning.md))
7. **`ruff format` is the formatter; `black` is not used.** Deliberate, recorded deviation from
   the charter. ([ADR-0005](docs/architecture/ADR/ADR-0005-tooling-and-quality-gates.md))
8. **A plugin is a directory with a `plugin.yaml`.** One model, two locations (filesystem and entry
   points). The core sees a `TechnologyProfile` projection, never a `Manifest`.
   ([ADR-0006](docs/architecture/ADR/ADR-0006-plugin-model.md))
9. **Nothing about plugins fails silently.** A broken manifest, an unimportable entry point, an
   unreadable settings schema and a shadowed name are all *reported*, never skipped quietly. A
   declared-but-unreadable schema is an error, not an absent one - otherwise a typo silently
   restores permissive validation.
10. **Manifest paths are confined at read time, not just at parse time.** Use
    `Manifest.resolve_path`; never join a manifest path by hand.
11. **The validation engine names no technology.** Rules key on `StackCategory`; anything
    genuinely technology-specific belongs in that technology's plugin, reached through
    `ComponentRuleProvider`. There is no `rules/postgres.py`.
    ([ADR-0008](docs/architecture/ADR/ADR-0008-validation-engine.md))
12. **A rule returns issues; it never raises to report one.** An exception escaping a rule - or a
    plugin's rule - is a defect in the rule, reported as an issue, and never stops the run.
13. **One `Issue` vocabulary** (`dps.core.issues`), shared by the settings port, the engine, plugin
    rules and the CLI. Do not add a second issue type.
14. **The frontend stack is Vite + React + TypeScript, with pnpm and Zustand.** The first non-Python
    code in DPS. No SSR, no Node server in production - DPS is a local tool, not a site. The dev
    server proxies to the API; there is no CORS on the API. API types are generated from the
    committed `openapi.json` with a drift check. See
    [ADR-0014](docs/architecture/ADR/ADR-0014-frontend-stack.md).
15. **The accessibility target is WCAG 2.1 AA**, decided up front because it is expensive to
    retrofit. The Wizard exists for the user who needs scaffolding; `eslint-plugin-jsx-a11y` is in
    CI and a non-keyboard-navigable control does not pass.
16. **The frontend never computes a model change and never validates.** Suggestions are applied by
    the server (ADR-0015). Settings schemas reach the browser to *render* a form; the server's
    `settings.schema` rule is the only settings validator
    ([ADR-0017](docs/architecture/ADR/ADR-0017-technology-catalog-over-http.md)).
17. **The API sees plugins only through the core ports.** `/v1/technologies` is built over
    `TechnologyCatalog` and `SettingsSchemaResolver`; a manifest never crosses the wire (ADR-0017).
18. **`dps serve --frontend DIR` serves the built Wizard from the API's own origin**, opt-in, with a
    client-routing fallback that never shadows `/v1`. Still no CORS
    ([ADR-0018](docs/architecture/ADR/ADR-0018-serving-the-built-wizard.md)).
19. **Canvas layout lives in `metadata.canvas`**, keyed by component id, written only when the user
    places a node. The core and server never read it
    ([ADR-0019](docs/architecture/ADR/ADR-0019-canvas-layout-in-metadata.md)).
20. **The Canvas and the Wizard are two views of one draft.** React Flow is controlled from
    `projectStore`, never a second source of truth; every pointer action has a keyboard path
    ([ADR-0020](docs/architecture/ADR/ADR-0020-the-canvas.md)).

---

## Standing rule: living documents before the next phase

Before any code for a new phase, milestone or increment - unprompted - make a docs-only commit
updating `ROADMAP.md`, this file, `AGENTS.md`, `CLAUDE.md`, an ADR for each architecture change (and
the ADR index), `docs/<module>/`, `CHANGELOG.md`, `HANDOFF.md`, and the phase scratchpad. Update
them again when the phase finishes. The checklist is in `AGENTS.md`.

---

## Commands

```bash
uv sync        # set up
make check     # exactly what CI runs: lint, typecheck, test, schema drift
```

| | |
|---|---|
| `make format` | rewrite to the canonical format |
| `make lint` | `ruff format --check` and `ruff check` |
| `make typecheck` | `mypy` strict |
| `make test` | `pytest` with branch coverage |
| `make schema` | regenerate the committed JSON Schema |
| `make check-frontend` | frontend lint, typecheck, test, API-types drift |
| `make frontend-api-types` | regenerate `openapi.d.ts` after `make schema` |
| `make serve` | build the Wizard and serve it with the API on one origin |

Plugins: `uv run dps plugins list` / `show NAME` / `lint`.
Validate: `uv run dps validate [FILE]` (`--warnings-as-errors` for CI).

Single test: `uv run pytest tests/unit/core/test_project.py::TestDerivations::test_with_component_revalidates`

---

## Development loop

Plan → Design → Document → Implement → Lint → Type Check → Unit Test → Integration Test →
Refactor → Update Docs → Update ADR → Update ROADMAP and CHANGELOG → Update AGENT → Deploy
milestone → Review → Next milestone

Never skip a stage. Build one module at a time.

### Phase handoff scratchpads

Every phase of work gets a **handoff scratchpad** at the repo root, created at the start of the
phase and kept current until the phase merges. The naming format is:

```
HANDOFF-[milestone]-[component].md
```

Examples: `HANDOFF-m6-api.md`, `HANDOFF-m7-wizard.md`, `HANDOFF-m8-canvas.md`.

A scratchpad is a transient companion to `HANDOFF.md` — `HANDOFF.md` is the durable, always-current
summary; the scratchpad is the fast-moving, phase-specific detail (where things stand, what is
committed vs uncommitted, the traps that cost time, the corrections applied, the known warts, and the
exact next steps). Read `AGENT.md` → `HANDOFF.md` before the scratchpad; the scratchpad does not
repeat them.

Create the scratchpad at the **start** of a phase, update it as work progresses, and delete it (or
let it be cleaned up) once the phase merges and `HANDOFF.md` has absorbed its durable conclusions.

## Definition of Done

A task is done when `make check` passes **and** the documentation obligations are met:

- Requirements and architecture documented
- ADR written if architecture changed, and added to the ADR index
- Module documentation under `docs/<module>/` - overview, architecture, api, sequence,
  limitations, future-work
- CHANGELOG, ROADMAP and AGENT updated
- No TODO left without an associated issue
- Self-reviewed

See [docs/architecture/13-documentation-strategy.md](docs/architecture/13-documentation-strategy.md).

---

## Done: M9 increment 1 - deploy from the CLI

`dps-deployment` (new distribution) validates, generates, checks secrets and runs
`docker compose` through a `ComposeRunner` port; the CLI wires the real runner. The API never
deploys (ADR-0021). `/healthz` and `/readyz` join the API outside `/v1` (ADR-0022). New facts a
contributor must not violate:

- Nothing in `dps-api` starts, stops or inspects a container.
- The real runner passes an argument list to `subprocess.run`, never a shell string.
- DPS never writes, logs or returns a secret value; it only checks that keys have values.

Built: 927 Python tests, `dps.deployment` at 100%; 258 frontend tests. A real `docker compose up`
has not been run in development (no Docker on the dev machine); `--dry-run` and every refusal were
exercised against the real CLI.

## Done: M8 increment 2 - suggestions, generate and save on the Canvas

Scope in `ROADMAP.md`; scratchpad `HANDOFF-m8-increment-2.md`. The Review step's suggestions,
generation and save UI became shared components the Canvas side panel also renders. No new ADR:
no endpoint, port, package or format changes, and ADR-0020 already settled that suggestions are
applied by the server. With it, M8 is done.

1. **One implementation per job, however many views need it.** `SuggestedFixes`,
   `GenerationPanel` and `SavePanel` each split into an action and its results, so the Review step
   keeps its button row and the Canvas stacks whole sections - from the same code.
2. **The accept sequence is a hook** (`useAcceptSuggestion`), so the Wizard and the Canvas run
   exactly the same apply → re-validate → re-suggest.
3. **`loadDocument` announces wholesale replacements** (`onReplace`); the Canvas carries its
   selection by component id. An ordinary edit gives a new object too (Immer), so this cannot be
   inferred from the outside.

## Done: M8 increment 1 - the Canvas, view and structural edits

Scope in `ROADMAP.md`; scratchpad `HANDOFF-m8-canvas.md`. A `/canvas` route over the shared
`projectStore`, React Flow controlled from the store, positions in `metadata.canvas`, a side panel
for keyboard-only editing. No new endpoint; the only Python change is a contract test that the
layout block survives save, load and validate unchanged.

1. **React Flow never owns state.** Nodes and edges are recomputed from the draft each render;
   change events become store actions. Only in-flight drag positions and the selection are local.
2. **The Canvas refuses only what the core cannot construct** (self-loop, exact duplicate edge);
   everything else it writes and lets validation judge.
3. **Removing or renaming a component carries its connections and position** - in the Wizard too,
   since it is the same store.

## Done: M7 increment 3 - finishing the Wizard

Three items; with them M7 is done (scope in `ROADMAP.md`):

1. **Validate on edit** - debounced, latest-request-wins; suggestions and artifacts are cleared on
   edit rather than auto-refreshed. A UI decision, no ADR.
2. **Schema-driven settings** - `GET /v1/technologies[/{technology}]` (ADR-0017) and a settings
   form rendered from the plugin's schema. The form renders; the server validates.
3. **Production serving** - `dps serve --frontend DIR` / `$DPS_FRONTEND_DIR`, `make serve`
   (ADR-0018).

Deferred past M7: batch apply, autosave, client-side pre-validation, diff-based conflict
resolution. Next milestone: M8 Canvas, which starts with ADRs and `docs/canvas/`.

## Done: M7 increment 2 - the rest of the loop

Recommendations, generation and persistence in the Wizard, plus **one API endpoint** the increment
turned out to need.

`/v1/recommend` returns a suggestion as four display fields and drops the change it describes, so a
browser had a sentence and no way to act on it. ADR-0013's "applying is a client-side operation"
was wrong. The fix is `POST /v1/recommend/apply` - stateless like the rest of that surface, taking
`{project, suggestion_id}` and returning the derived document, computed by the real
`Suggestion.apply`. See [ADR-0015](docs/architecture/ADR/ADR-0015-applying-a-suggestion.md).

Three rules this increment adds:

1. **The frontend never computes a model change.** `recommendationStore.accept(id)` posts to the
   API and hands the returned document to `projectStore.replace()`. A TypeScript `applySuggestion`
   would be a second definition of the model (ADR-0003) that does not re-run `Project.with_*`'s
   invariants.
2. **The apply endpoint rebuilds the suggestion set from the submitted draft.** It never trusts an
   id as a capability - the id is resolved against a set just computed from the caller's own
   document.
3. **`unknown_suggestion` (404) is normal, not exceptional.** A stale id and a double-apply both
   land there. Clients refresh in place from `detail.available` rather than surfacing an error.

## Open items carried forward

**Optimistic concurrency landed** in ADR-0016, after being deferred twice for wanting a client to
report conflicts to. `ProjectRepository.save` takes an optional `expected_version_number`; the API
reads it from `If-Match` and returns `409 version_conflict` with the version to load; the Wizard
tracks the version its draft came from and offers to load the newer one. The comparison happens
inside the row lock that already serialised the numbering, which is why the M6 lock turned out to
be the hard part of a feature not yet designed.

Two things remain outstanding from M6:

- ~~A health endpoint~~ - landed in M9 increment 1 as `/healthz` and `/readyz` (ADR-0022).
- **Authentication.** DPS has no user model anywhere, so adding auth means inventing one - an ADR
  of its own and probably a milestone of its own.

**Until authentication lands, this server must not face a network you do not control.** `dps serve`
binds loopback by default for that reason, and the Wizard inherits the constraint.
