# Roadmap

Milestones are sequenced so that each one has something real to build on. Check where a request
falls here before building something that depends on a milestone that has not happened yet.

| | Milestone | Status | Delivers |
|---|---|---|---|
| **M0** | Governance | ✅ Done (0.2.0) | Repository structure, ADR discipline, toolchain, CI, quality gates |
| **M1** | Project Model | ✅ Done (0.2.0) | Canonical Project Model, file format, schema versioning, plugin seam |
| **M2** | Plugin SDK | ✅ Done (unreleased) | Plugin discovery, manifest, registry, settings schemas, CLI |
| **M3** | Validation | ✅ Done (unreleased) | Compatibility rules that explain *why* an architecture is invalid |
| **M4** | Recommendation | ✅ Done (unreleased) | Deterministic rule engine, `dps recommend`, AI-advisor port for M10 |
| **M5** | Artifact Generator | ✅ Done (unreleased) | Docker Compose via Jinja2 templates; the TemplateProvider port |
| **M6** | Backend | ✅ Done (unreleased) | Persistence and versioning; the FastAPI HTTP API |
| **M7** | Wizard | ✅ Done (unreleased) | Guided UI for beginners |
| **M8** | Canvas | ✅ Done (unreleased) | React Flow canvas for experienced users |
| **M9** | Deployment | 🚧 In progress | Incremental, Docker-first deployment |
| **M10** | AI Copilot | Planned | Conversational architecture design |
| **M11** | Reverse Engineering | Planned | Reconstruct a project model from existing infrastructure |

## Completed

### M0 - Governance (0.2.0)

Repository skeleton, the ADR process and its index, the uv workspace, ruff, strict mypy, pytest
with a coverage floor, `make check`, pre-commit, and GitHub Actions running all of it on Python
3.12 and 3.13.

The Definition of Done is now checkable rather than aspirational.

### M1 - Project Model (0.2.0)

The Canonical Project Model: immutable, strictly typed, technology-agnostic, with a canonical YAML
file format that round-trips exactly and a versioned document schema. Includes the derived
topology view (startup order, cycle detection), a generated and CI-enforced JSON Schema, and the
`SettingsSchemaResolver` port that M2 will implement.

211 tests, 100% branch coverage. See
[docs/project-model/](docs/project-model/overview.md) and
[ADR-0003](docs/architecture/ADR/ADR-0003-canonical-project-model.md).

### M2 - Plugin SDK (unreleased)

Every supported technology becomes an isolated plugin owning its own metadata and settings schema.
No technology-specific logic belongs in the core.

The Plugin SDK ships as `dps-plugin-sdk` (manifest parsing, discovery, registry) and `dps-cli` (the
`dps` command). A plugin is a directory with a `plugin.yaml` manifest, discoverable from the
filesystem or from installed entry points. The registry implements the core's `SettingsSchemaResolver`
(replacing the permissive default) and the new `TechnologyCatalog` port, so the recommendation and
validation engines can ask about a technology without the core ever importing a plugin. Conflict
resolution is "filesystem wins, loudly"; `--strict-plugins` turns shadowing into a hard error for
CI. The `python_module` capability contract (`PluginRules`) is reserved, loaded in M3.

Scope delivered:

- Plugin discovery through filesystem paths and entry points, behind one `PluginSource` model
- Plugin manifest (`plugin.yaml`) with versioned shape, strict `category`, open-enum `profile`,
  `requires_dps` forward-compat, path-referenced settings schemas and templates with path confinement
- A real `SettingsSchemaResolver` implementation, replacing `PermissiveSettingsResolver`
- The `dps` CLI: `plugins list`, `plugins show`, `--strict-plugins`
- ADR-0006 (plugin model) and ADR-0007 (`DATA_QUALITY` category)

- `plugins/postgres`, the reference plugin: a manifest and a settings schema, no Python at all,
  pinned by the integration suite so it cannot drift from the code
- Module documentation for both new packages, and ADR-0006 / ADR-0007

Deferred to later milestones: the remaining reference plugins (Airflow, Kafka) and the plugin
authoring guide. `plugins/dbt` landed with M3, when there were validation rules for it to carry -
a manifest with nothing in it would exercise the same code path and teach nothing new.

345 tests, 98% branch coverage, enforced per package. See
[docs/plugin-sdk/](docs/plugin-sdk/overview.md), [docs/cli/](docs/cli/overview.md),
[ADR-0006](docs/architecture/ADR/ADR-0006-plugin-model.md) and
[ADR-0007](docs/architecture/ADR/ADR-0007-data-quality-category.md).

### M3 - Validation (unreleased)

Compatibility rules that explain *why* an architecture is invalid, not merely that it is.

`dps-validation` is a package depending on `dps-core` **only**; settings schemas and
plugin-contributed rules arrive through ports the core declares and the registry implements, which
is what makes those ports load-bearing rather than ceremonial.

The load-bearing insight: the charter's examples are not about technologies. "Kafka without
consumers" is *a streaming component with no inbound reader*, equally true of Kinesis and Pulsar.
Keyed on `StackCategory`, these rules work before any plugin exists.

Scope delivered:

- Eleven rules over structure (cycles, isolation), layers (the category-level "X without Y" set),
  host ports, technologies, and settings - each a small, independently testable unit
- A deterministic `ValidationReport`, and a `Validator` in which one broken rule cannot take down
  the run
- Loading the capability contract reserved in M2: `python_module` -> `RULES_FACTORY` ->
  `PluginRules`, widened to take a `RuleContext` so a plugin can reason about its neighbours
- `plugins/dbt`, the second reference plugin and the first with code
- `dps validate [FILE]`, with `--warnings-as-errors`
- ADR-0008 (validation engine) and ADR-0009 (capability contract, superseding part of ADR-0006)

Deferred: rule suppression and `--json` output, both waiting on a decision about where DPS
configuration lives; auto-fix, which belongs to M4.

510 tests, 99% branch coverage, enforced per package. See
[docs/validation/](docs/validation/overview.md),
[ADR-0008](docs/architecture/ADR/ADR-0008-validation-engine.md) and
[ADR-0009](docs/architecture/ADR/ADR-0009-capability-module-contract.md).

### M4 - Recommendation (unreleased)

Two layers, per the charter. A **deterministic rule engine** using compatibility rules, and a port
reserved for the **AI architectural advisor** M10 builds on top of it. The AI never edits the
project model directly: whatever it proposes goes through the same verify-by-validating gate as a
deterministic rule's own suggestions.

M3 left the input ready. Every issue carries a `remedy` in prose, and several rules know exactly
what the fix is; M4 turns that into a proposed change to the model a user can review, accept or
discard.

The open question - a whole candidate `Project`, or a patch - is settled in
[ADR-0010](docs/architecture/ADR/ADR-0010-recommendation-representation.md): a `Suggestion` wraps
exactly one `Project.with_*` derivation. Reviewable one change at a time, which is what an AI
advisor needs, and simple enough that verifying one means applying it and re-validating the
result - no separate diff or patch format to keep in sync with the model.

Scope delivered:

- A deterministic recommender over the validation report and the technology catalog: given what is
  wrong and what plugins exist, proposes the components and connections that would fix it -
  `ConnectExistingCounterpart` answers all seven `deps.*` category-level gaps, `SuggestKnownTechnology`
  swaps an unknown technology for an installed one in the same category
- `Suggestion`, `RecommendationRule`, `RecommendationReport` and the `Recommender` engine, each
  mirroring its validation-engine counterpart: one rule that raises, or one suggestion that cannot
  be applied, is reported as a failure and never stops the run
- `dps recommend [FILE]`, with `--accept ID` to apply one suggestion and save the project
- `Advisor`, the AI layer's port - structurally identical to `RecommendationRule` - so the
  deterministic engine works, and is fully useful, without it

71 tests in `dps-recommendation`, plus CLI coverage. See
[docs/recommendation/](docs/recommendation/overview.md) and
[ADR-0010](docs/architecture/ADR/ADR-0010-recommendation-representation.md).

### M5 - Artifact Generator (unreleased)

Jinja2 templates turning a validated `Project` into real deployment artifacts. M5 renders exactly
one target: Docker Compose. The charter and the original ROADMAP named Helm, Terraform, dbt
profiles, DAGs, and diagrams as generation targets; shipping all of them in one milestone is the
same mistake as shipping all five data domains at once. Docker Compose is the only target that is
independently runnable and locally testable; everything else depends on infrastructure or targets
that do not exist yet.

The generator is its own package, `dps-generation`, depending on `dps-core` only. It reaches the
plugin world through the `TemplateProvider` port (the fourth port the `Registry` implements
structurally). A plugin template renders only the technology-specific fragment (`image`, `command`,
technology-specific `environment`); the engine owns and merges the structural fields (`ports`,
`volumes`, secret placeholders, `deploy.resources`, `depends_on`), silently overwriting anything a
template sets under those keys. The model is the source of truth for structural facts.

Output is wholesale overwrite into `-o DIR`. Generation is gated on validation: `dps generate`
refuses to run if the `Validator` reports errors.

Scope delivered:

- The `TemplateProvider` port in `dps.core.ports.templates`, implemented by the `Registry`
- `dps-generation`: rendering (Jinja2), structural-field merging, the `Generator` engine, and the
  `GenerationReport` / `GenerationProblem` result types
- The postgres reference template (`plugins/postgres/templates/docker-compose.yml.j2`)
- `dps generate [FILE] -o DIR` with a hard validation gate
- ADR-0011 (artifact generation)

Deferred to later milestones: Helm (M9), Terraform, dbt profiles, DAGs, diagrams; diff-aware output
and `--force`; per-connection network segmentation.

See [docs/generation/](docs/generation/overview.md) and
[ADR-0011](docs/architecture/ADR/ADR-0011-artifact-generation.md).

### M6 - Backend (unreleased)

PostgreSQL persistence and project versioning behind a `ProjectRepository` port, then an HTTP API
over it. Two increments, both done.

**Increment 1 - persistence and versioning.** A **document store, not a relational decomposition**:
each saved version is the canonical JSON document the codec already writes to a file, in one JSONB
column. There is no components table and no connections table, because a second mapping between the
model and a schema is a second representation of one fact - which is what ADR-0003 rejects, and
what the codec's round-trip property test already makes unnecessary.

Storage is **append-only**. Every save inserts a new version; nothing updates one. That is the
immutable model carried into the database, and it makes rollback an append ("load version N, save
it") rather than a destructive operation.

Two version numbers, deliberately distinct: the author's `Project.version` string, which they need
never change, and the repository's monotonic counter, unique per project. Implementing this found a
gap in ADR-0012's own rollback story - "load version N" is impossible when the address can name
three versions - so the port carries both `load` and `load_version`.

- `ProjectRepository` port in `dps.core.ports.projects`, with `InMemoryProjectRepository` as the
  default and test double - the core's first **async** port
- `dps-backend`: async SQLAlchemy 2.0, the two-table schema, and Alembic migrations
- `dps projects save | list | versions | load | delete`, bridging async to sync with `asyncio.run`
- One behavioural contract run against **both** implementations; the SQLAlchemy repository runs it
  in-process against SQLite, so the real query code is covered without a database service
- CI runs a PostgreSQL service, so the PostgreSQL-only assertions - JSONB storage,
  `SELECT ... FOR UPDATE` under concurrency, and that the migration matches the ORM - actually run

See [ADR-0012](docs/architecture/ADR/ADR-0012-project-persistence.md) and
[docs/backend/](docs/backend/overview.md).

**Increment 2 - the HTTP API.** FastAPI over the repository, shipping as an eighth distribution,
`dps-api`. The persistence layer is already async, so there is no bridge and no thread pool on that
path - which is why the port was made async in the previous increment, before there was an HTTP
server to justify it.

The open question from increment 1 - whether validate/recommend/generate address a *stored* project
or a *submitted* one - is settled in favour of **submitted**, and recorded in
[ADR-0013](docs/architecture/ADR/ADR-0013-http-api.md):

```
POST /v1/validate | /v1/recommend | /v1/generate    a project in the body, nothing stored
      /v1/projects/...                              save, list, load, delete
```

Two surfaces that do not know about each other. A user halfway through the Wizard has a draft that
exists nowhere but their browser, and the draft is exactly what they want checked; an API that
could only answer questions about stored projects would force a save before a question, which
either fills an append-only history with keystrokes or invents a scratch store to avoid it.

The wire format is the canonical document - the same JSON the codec writes, described by the same
published schema. There is no API-specific project type, because a second definition of a project
is a second thing to keep in sync and the round-trip guarantee (ADR-0004) would stop at the HTTP
boundary.

- `dps-api`: the app factory, the two route surfaces, and the error handlers that turn a `DpsError`
  into a response body carrying the message the core already wrote
- `dps serve`, binding loopback by default because nothing is authenticated
- `docs/reference/openapi.json`, generated and committed, with a drift check in `make check` - the
  arrangement `project-model.schema.json` has had since M1
- Endpoint tests against `InMemoryProjectRepository`, needing neither a database nor installed
  plugins

Deferred, deliberately: optimistic concurrency, a health endpoint, and authentication. The first
two are scoped to their consumers (a client that can show a conflict; M9's deployment probes). The
third needs a user model, which DPS does not have anywhere - adding auth means inventing one, and
that is an ADR of its own.

See [ADR-0013](docs/architecture/ADR/ADR-0013-http-api.md) and [docs/api/](docs/api/overview.md).

## Done: M7 - Wizard

A guided, form-driven UI for the engineer who is competent in software but new to the data stack.
The Wizard is DPS's front door ([PRODUCT.md](PRODUCT.md)): the user answers a sequence of questions,
the Wizard assembles their answers into a Canonical Project Model document, and the user validates
it - learning the domain from the issues, which each carry *what is wrong, why it matters, and what
to do* as four separate fields.

M7 is the first code in the repository that is not Python. The frontend stack is settled in
[ADR-0014](docs/architecture/ADR/ADR-0014-frontend-stack.md): **Vite + React + TypeScript**, with
pnpm for packages and Zustand + Immer for state. The README's prior "Next.js" line was explicitly
not a commitment; the ADR records why Vite is the thinnest stack that serves a loopback-bound local
tool and carries forward to M8's Canvas (React Flow).

The Wizard builds a **draft** that lives in the browser. The operations surface
(`/v1/validate`, `/v1/recommend`, `/v1/generate`) takes that draft in the body and stores nothing
(ADR-0013) - which is what the API was designed for. A Vite dev proxy routes `/v1` to
`127.0.0.1:8000`, so the API needs no CORS configuration and its "loopback by default, no auth"
stance is unchanged.

API response shapes are generated from the committed `openapi.json` via `openapi-typescript`, with
a drift check in CI - the same convention the Python side uses for `project-model.schema.json`.

The accessibility target is **WCAG 2.1 AA**, decided up front ([PRODUCT.md](PRODUCT.md)) because it
is expensive to retrofit, and enforced statically by `eslint-plugin-jsx-a11y`.

### Increment 1 - the teaching loop (done)

The core interaction: design (guided form) → validate → read the remedy → edit. Scope:

- The `frontend/` Vite + React + TS application, with pnpm, ESLint (jsx-a11y), Vitest, and the
  `make frontend-*` / `check-frontend` targets wired in alongside the Python toolchain
- A CI job for the frontend (setup-node + pnpm, lint, typecheck, test, API-types drift check)
- A generated API client typed for all seven endpoints, exercised by one (`/v1/validate`)
- A project-builder store (Zustand + Immer) holding the draft in the canonical document shape
- A five-step guided form: project metadata, components, connections, environments, review
- On-demand validation from the Review step, rendering each issue as four separate fields (rule,
  severity, message, remedy). The user asks; the Wizard does not validate as they type. Automatic
  validation on edit is increment 2 - the API already supports it (it takes the draft in the body
  and stores nothing), so this is a UI choice, not an architectural limit

### Increment 2 - the rest of the loop (done, PR #7; optimistic concurrency followed in PR #8)

Recommendations (accept/apply), generation (artifact preview and download), and persistence (save,
load, version history).

Building it found that the loop could not be closed as planned. `/v1/recommend` returns a
suggestion as four *display* fields - id, rule, summary, components - and the change it describes
is not among them. The concrete `Suggestion` classes carry it server-side (`AddConnection` has a
`Connection`; `UpdateComponentTechnology` has a component id and a technology), but the API
flattened it away, so a browser given a suggestion had nothing to apply. ADR-0013's claim that
"applying is a client-side operation" was wrong about that.

So this increment adds one API endpoint before the UI work:

```
POST /v1/recommend/apply   { project, suggestion_id } -> { project: <derived> }
```

Stateless like the rest of that surface. The server rebuilds the suggestion set from the submitted
draft, resolves the id against it, applies it with the real `Suggestion.apply`, and returns the
result - so model derivation stays in one language (ADR-0003) and the id cannot name a change the
recommender would not have proposed for exactly this draft. See
[ADR-0015](docs/architecture/ADR/ADR-0015-applying-a-suggestion.md).

Scope:

- `POST /v1/recommend/apply`, with `unknown_suggestion` as a 404 for a stale or already-applied id
- Three more frontend stores, one per answer the API gives: recommendations, generation,
  persistence. None of them holds the draft; only `projectStore` does
- Accept a suggestion, watch the issue disappear; preview and download generated artifacts; save,
  load, and browse version history with both version numbers shown honestly

Deferred: batch apply (needs a partial-success response shape), autosave (would fill an append-only
history with keystrokes), and schema-driven component settings (needs an endpoint exposing plugin
settings schemas, which does not exist).

### Increment 3 - finishing the Wizard (done)

The three items that stood between the Wizard and being usable without the CLI next to it. When
this increment merges, M7 is done.

- **Validate on edit.** The Wizard validates the draft automatically, debounced, as it changes.
  ADR-0013 shaped the operations surface for exactly this; it is a UI decision, not an
  architectural one. A response for an older draft is discarded, never shown over a newer one, and
  the on-demand Validate button stays for users who want it. Suggestions and generated artifacts
  are *not* refreshed automatically - they are cleared when the draft changes, because a stale
  suggestion would 404 (ADR-0015) and a stale artifact would describe a different project.
- **Schema-driven component settings.** `GET /v1/technologies` and
  `GET /v1/technologies/{technology}` expose the installed technologies and their settings schemas,
  built over the `TechnologyCatalog` and `SettingsSchemaResolver` ports - never the manifest.
  The Components step offers the installed technologies and renders a settings form from the
  schema. The schema is for rendering; the server still validates
  ([ADR-0017](docs/architecture/ADR/ADR-0017-technology-catalog-over-http.md)).
- **Production serving.** `dps serve --frontend DIR` (or `$DPS_FRONTEND_DIR`) serves the built
  Wizard from the API's own origin, with a client-side-routing fallback that never shadows `/v1`.
  `make serve` builds and runs it. One process, no Node at runtime, still no CORS
  ([ADR-0018](docs/architecture/ADR/ADR-0018-serving-the-built-wizard.md)).

Still deferred, each for its stated reason: batch apply, autosave, client-side pre-validation, and
resolving a conflict by diff.

## Done: M8 - Canvas

A node-graph editor for the experienced user: components are nodes, connections are edges. The
three questions M8 had to answer before code are settled:

- **Where positions live** - under the free-form `metadata.canvas` block, keyed by component id,
  written only when the user places a node. No core change, no schema change, no migration
  ([ADR-0019](docs/architecture/ADR/ADR-0019-canvas-layout-in-metadata.md)).
- **How it relates to the Wizard** - a `/canvas` route in the same app over the same
  `projectStore`; React Flow (`@xyflow/react`) is controlled from the store, never a second source
  of truth. Structural edits are user edits; suggestions stay on the server, so ADR-0015 is not
  reopened ([ADR-0020](docs/architecture/ADR/ADR-0020-the-canvas.md)).
- **Keyboard access** - focusable nodes and edges with accessible names, arrow-key moves, Delete,
  and a side panel that offers a non-pointer path for every structural edit (ADR-0020).

### Increment 1 - view and structural edits (done)

- `/canvas` route (lazy-loaded) and a shared header with a Wizard/Canvas switch and the validation
  status; `useAutoValidate` mounted once for both views
- Components as nodes (id, technology, category, issue count), connections as role-labelled edges;
  default layout by category column for unplaced nodes
- Drag or arrow-key to move (persisted to `metadata.canvas`); add a component; connect by drag or
  "Connect to..."; delete nodes and edges; a side panel editing the selected component (same fields
  and settings form as the Wizard) or connection, with that component's issues
- `projectStore`: `setPosition`; removing a component also removes its connections and position;
  renaming one carries its connections and position along
- Built: 240 frontend tests (Canvas at 100% lines), 873 Python tests. React Flow is a lazy chunk;
  the Wizard's bundle is unchanged in size

### Increment 2 - suggestions, generate and save on the Canvas (done)

The Review step's three jobs come to the Canvas, and are shared rather than copied: its
suggestions, generation and save UI become components both views render, over the same stores.

- `useAcceptSuggestion` - the accept loop (apply → re-validate → re-suggest) as a hook, so both
  views run exactly the same sequence
- `SuggestedFixes`, `GenerationPanel`, `SavePanel` - components the Review step and the Canvas
  side panel both render; the Review step keeps its layout and its tests
- Canvas: a **Fixes** section (suggest for the whole project; a suggestion names the components it
  touches and its nodes are highlighted), and **Generate / Save** with artifact preview, version
  history and conflict handling
- After an accept or a load the Canvas keeps the selection on the same component

No new endpoint; ADR-0020 already records that Canvas suggestions go through
`/v1/recommend/apply` and are never applied locally.

Built: 258 frontend tests, 873 Python tests. The Review step's 15 tests pass unchanged against the
shared components.

### After M8

Still deferred, each for its reason (`docs/canvas/future-work.md`): graph-aware auto-layout
("tidy up" - a ~300 kB dependency for a convenience), viewport persistence, environments on the
graph (waiting on per-environment overrides in the model).

## In progress: M9 - Deployment

From a file a user could run to a platform that is running. The questions M9 had to answer before
code are settled:

- **Who runs Docker** - the CLI only: `dps deploy`, `dps status`, `dps teardown`. The API and the
  UIs do not deploy, because the API is unauthenticated
  ([ADR-0021](docs/architecture/ADR/ADR-0021-deployment-from-the-cli.md)).
- **Where secrets come from** - the environment or an `--env-file`, checked before anything starts;
  DPS writes a `.env.example` with empty values and never writes or prints a value (ADR-0021).
- **What incremental means** - `docker compose -p <project> up -d --remove-orphans`: Compose
  recreates what changed, removes deleted components, keeps volumes (ADR-0021).
- **Health of DPS itself** - `GET /healthz` (liveness) and `GET /readyz` (the store can serve)
  ([ADR-0022](docs/architecture/ADR/ADR-0022-health-endpoints.md)).

### Increment 1 - deploy with Docker Compose from the CLI (done)

- New distribution `dps-deployment`: the `ComposeRunner` port, `DockerComposeRunner` (argument
  lists, never a shell), secret checks, and the `Deployer` (validate → generate → write → check
  secrets → compose)
- `dps deploy [FILE] [--dir DIR] [--env-file FILE] [--dry-run]`, `dps status`, `dps teardown
  [--volumes]`
- `/healthz` and `/readyz` in `dps-api`, outside `/v1` and the OpenAPI schema
- The test suite stays Docker-free (a fake runner); the real runner is checked by hand

Built: 927 Python tests (`dps.deployment` at 100% branch coverage), 258 frontend tests. Checked by
hand: `--dry-run`, the missing-secret refusal and the "Docker not installed" refusal against the
real CLI. A real `docker compose up` has not been run in development (no Docker on that machine) -
see the README's Deployment section to try it.

Deferred: deploying from the API/UIs (needs authentication), waiting for health (`up --wait`),
deployment history, Helm, remote Docker contexts. See [docs/deployment/](docs/deployment/overview.md).

## Deferred, with a reason

These are known gaps that are waiting on something specific rather than on time:

- **Per-environment component overrides** - needs an ADR on merge semantics before it is written
  ([future-work](docs/project-model/future-work.md))
- **Typed project diffing** - **it now has its consumer.** ADR-0016 made a save conflict
  detectable, and resolving one means "load theirs, reapply mine", which wants a diff and a guided
  reapply rather than a wholesale replace. This is the next thing worth designing
- **Publishing `dps-core` and `dps-plugin-sdk` to PyPI** - the gate on third-party plugins
  existing at all, waiting on the manifest format holding still across a few more plugins
- **The plugin authoring guide** - waiting on a second and third plugin, so it documents what was
  actually confusing rather than what seems likely to be
  ([future-work](docs/plugin-sdk/future-work.md))
