# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Milestones **M2 - Plugin SDK**, **M3 - Validation**, **M4 - Recommendation**,
**M5 - Artifact Generator**, **M6 - Backend** (persistence + HTTP API), **M7 - Wizard** and
**M8 - Canvas**.

### Added

**Deployment, increment 1 - deploy from the CLI** (`dps-deployment/`, `dps-cli/`, `dps-api/`, M9)

- **`dps deploy [FILE]`** - validate, generate into `.dps/deploy/<project>/`, check that every
  secret has a value (environment or `--env-file`), then `docker compose up -d --remove-orphans`.
  `--dry-run` does everything but run Compose. **`dps status`** and **`dps teardown [--volumes]`**
  (ADR-0021).
- **`GET /healthz`** and **`GET /readyz`** on `dps serve` (ADR-0022).
- The API and UIs do not deploy; DPS never writes or prints a secret value.
- New distribution `dps-deployment` (100% branch coverage). 927 Python tests, 258 frontend tests.

**Canvas, increment 2 - suggestions, generate and save** (`frontend/`, M8)

- **Fixes, Generate and Save on the Canvas** - the Review step's three jobs, as components both
  views render (`SuggestedFixes`, `GenerationPanel`, `SavePanel`), so there is one implementation of
  each. The Review step's behaviour and tests are unchanged.
- **`useAcceptSuggestion`** - the accept sequence (apply on the server, re-validate, re-suggest) as
  one hook (ADR-0015).
- Focusing a suggestion's Accept button marks the nodes that fix would change, on the node and in
  its accessible name.
- After an accepted fix or a loaded version the Canvas keeps the selection on the same component,
  even when indices shift; a selection whose component is gone is cleared.
- 258 frontend tests, 873 Python tests. M8 is complete.

**Canvas, increment 1 - view and structural edits** (`frontend/`, M8)

- **`/canvas`** - the draft as a React Flow graph: components are nodes (id, technology, category,
  issue count as text), connections are role-labelled edges. Same draft as the Wizard; switch views
  from the new shared header at any time. Lazy-loaded, so the Wizard does not download React Flow.
- Drag or arrow-key nodes; positions are saved in `metadata.canvas` (ADR-0019). Unplaced nodes get
  a deterministic layout by category, which is never written into the document.
- Add components, connect by drag or by "Connect to..." in the side panel, delete with Delete /
  Backspace or a button. The side panel edits the selected component with the same fields and
  settings form as the Wizard, lists its connections and issues, and edits a connection's role.
- Every pointer action has a keyboard path; nodes and edges have accessible names (ADR-0020).
- Removing a component now also removes its connections (and position); renaming one carries them
  along - in the Wizard too. Previously a removal left connections that made the document
  unparseable.
- `ProjectDocument.metadata` is typed `Record<string, unknown>`, matching the model.
- ADR-0019, ADR-0020, `docs/canvas/`. 240 frontend tests, 873 Python tests.

**Wizard, increment 3 - finishing it** (`frontend/`, `dps-api`, `dps-cli`, M7)

- **Validate on edit.** The draft is validated automatically after a short pause in editing, with
  the latest request winning: a response for an older draft is discarded, never shown over a newer
  one. An issue count follows the user through every step. Suggestions and generated artifacts are
  cleared on edit rather than silently refreshed - a stale suggestion would 404 (ADR-0015) and a
  stale artifact describes a different project.
- **`GET /v1/technologies` and `GET /v1/technologies/{technology}`** - the installed technologies
  and their settings schemas, built over the `TechnologyCatalog` and `SettingsSchemaResolver`
  ports so no plugin manifest crosses the wire. `404 unknown_technology` carries
  `detail.available`. See ADR-0017.
- **Schema-driven component settings.** The Components step offers the installed technologies
  (free text still allowed), sets the category from the catalog, and renders a settings form from
  the plugin's JSON Schema, with the plugin author's descriptions as help text. The form renders;
  the server validates - constraint violations arrive as `settings.schema` issues.
- **`dps serve --frontend DIR`** (and `$DPS_FRONTEND_DIR`) serves the built Wizard from the API's
  own origin, with an `index.html` fallback for client routes that never shadows `/v1`. `make
  serve` builds and runs it. See ADR-0018.
- ADR-0017 and ADR-0018. `AGENTS.md` and `CLAUDE.md` brought up to date, and a standing rule added
  to them and `AGENT.md`: the living documents and ADRs are updated before each new phase's code.
- Suggestion, generation and validation stores are latest-request-wins: a response that arrives
  after a newer request, or after the draft changed, is dropped.
- 872 Python tests, 183 frontend tests. M7 is complete.

**Wizard UI** (`frontend/`, M7 increment 1)

- The first code in DPS that is not Python. A Vite + React + TypeScript single-page application,
  managed with pnpm alongside the `uv` workspace. The frontend stack is settled in
  [ADR-0014](docs/architecture/ADR/ADR-0014-frontend-stack.md): Vite is the thinnest stack for a
  loopback-bound local tool, and it carries forward to M8's Canvas (React Flow) without a rewrite.
  The README's prior "Next.js" line was explicitly not a commitment.
- The dev server (`pnpm dev`, port 5173) proxies `/v1` to `dps serve` on `127.0.0.1:8000`, so the
  API needs no CORS configuration and its "loopback by default, no auth" stance (ADR-0013) is
  unchanged.
- API response types are generated from the committed `docs/reference/openapi.json` via
  `openapi-typescript`, with a drift check in `make check-frontend` and CI - the same convention the
  Python side uses for `project-model.schema.json`. The client in `src/api/client.ts` is typed for
  all seven endpoints, exercised by one (`/v1/validate`) in this increment.
- A project-builder store (Zustand + Immer) holding the draft in the canonical document shape, and
  a validation store for the report. One store per concern, not one global god-store.
- A five-step guided form: project metadata, components, connections, environments, review. The
  Review step assembles the draft as YAML and offers a Validate button that POSTs to `/v1/validate`.
- On-demand validation rendering each issue as four separate fields (rule, severity, message,
  remedy), because teaching is a product function - a beginner learns the domain from the issues.
  Validation runs when the user asks for it, not as they type; validating on edit is increment 2.
- The accessibility target is WCAG 2.1 AA, enforced statically by `eslint-plugin-jsx-a11y` in CI.
- `make` targets: `frontend-install`, `frontend-dev`, `frontend-build`, `frontend-test`,
  `frontend-lint`, `frontend-api-types`, `check-frontend`. A frontend CI job runs lint, typecheck,
  test, and the API-types drift check.
- Module documentation under `docs/wizard/` (overview, architecture, api, sequence, limitations,
  future-work) and ADR-0014 in the index.

**Wizard, increment 2** (`frontend/`, `dps-api`, M7)

- `POST /v1/recommend/apply` - **a new API endpoint**, because the loop could not be closed
  without one. `/v1/recommend` returns a suggestion as four *display* fields and drops the change
  it describes, so a browser had a sentence and no way to act on it; ADR-0013's claim that
  "applying is a client-side operation" was wrong about that. The endpoint takes
  `{project, suggestion_id}`, rebuilds the suggestion set from the submitted draft, applies the
  named one with the real `Suggestion.apply`, and returns the derived document. Stateless like the
  rest of that surface. Model derivation therefore stays in one language (ADR-0003), and an id
  cannot name a change the recommender would not have proposed for exactly this draft. See
  ADR-0015.
- `unknown_suggestion` (404) for an id that is not in a fresh run. That covers two *ordinary*
  cases, not just typos: an id taken before an unrelated edit, and a suggestion applied twice - the
  first apply closes the gap, so the next run does not propose it. `detail.available` carries the
  current ids so a client refreshes in place instead of surfacing an error.
- Accept a suggestion in the Wizard and watch the issue disappear: apply, then re-validate, then
  refresh the suggestion list. The browser never computes a model change.
- Generation: preview and download the rendered `docker-compose.yml`. The Generate button is
  disabled while the project has errors and says why, because generation is gated (ADR-0011) and a
  greyed-out button that explains itself teaches more than a 422 does. `validation_failed` and
  `nothing_generated` are distinguished in the UI - same status, different fixes.
- Persistence: save a version, list saved projects, browse version history, and load one back.
  Both numbers are shown side by side, with a caption saying which is unique, because `version` is
  the author's own string and is *not* unique while `version_number` is.
- Three more stores - recommendations, generation, persistence - each holding one answer the API
  gave about the draft. None of them holds the draft; only `projectStore` does.
- 125 frontend tests, 97% line and 93% branch coverage; 816 Python tests.

**Optimistic concurrency** (`dps-core`, `dps-backend`, `dps-api`, `dps-cli`, `frontend/`)

- Closes a live data-loss path. Append-only storage guaranteed no *version* was ever lost, but two
  authors who both loaded version 3 produced versions 4 and 5, and version 5 did not contain
  version 4's change - a silent revert, with neither author told. The Wizard's Save button made
  this reachable by people rather than by scripts, so the reason it had been deferred twice (a
  conflict needs a client to report it to) expired. See ADR-0016.
- `ProjectRepository.save` gains an optional `expected_version_number`. `None` - the default -
  appends unconditionally, so every existing caller is unaffected and a single author never has to
  learn about concurrency. An integer refuses the save unless that version is genuinely newest;
  `0` means "must not exist yet". `VersionConflictError` joins the core's errors, with a message
  that names the version to load.
- The comparison happens **inside the row lock that already serialised the numbering**, between
  reading the maximum and inserting - the one placement where it cannot pass and then stop being
  true. An integration test races two compare-and-swaps against a real PostgreSQL server and
  asserts exactly one wins.
- `POST /v1/projects` reads `If-Match: "<version_number>"` and returns `409 version_conflict` with
  `detail.actual` naming the version to load. `GET /v1/projects/{name}` and
  `.../versions/{n}` return a matching `ETag`, so a client never constructs the tag itself. The
  load resolves an exact version *before* fetching it, so the tag and the document are always the
  same version. A weak or malformed `If-Match` is a `400` rather than an ignored header - silently
  dropping requested protection would look like it worked.
- `dps projects save --expect-version N` for the same behaviour from the CLI.
- The Wizard tracks the version its draft came from, sends it on every save, and renders a conflict
  as what it is - news about the world, with the version to load and an offer to load it - rather
  than as a failure. It says plainly that nothing was lost and that loading replaces the screen.
- 850 Python tests (9 new contract cases run against **every** repository implementation), 133
  frontend tests.

Deferred to M7 increment 2: recommendations (accept/apply UI), generation (artifact preview),
persistence (save, load, version history), and schema-driven component settings forms.

**HTTP API** (`dps-api`, M6 increment 2)

- New workspace package - the eighth distribution. It is the composition root: it depends on six of
  the seven other packages (everything except `dps-plugin-sdk`'s discovery, which it builds a
  `Registry` from) and nothing depends on it. Deliberately not folded into `dps-backend`, which
  would make FastAPI a transitive dependency of everything that talks to the database - starting
  with the CLI, which needs no HTTP server (ADR-0001, ADR-0013).
- Two surfaces that do not know about each other. `/v1/validate`, `/v1/recommend`, `/v1/generate`
  take a project **in the request body** and store nothing - a draft that exists nowhere but a
  browser is exactly what a user wants checked. `/v1/projects/...` saves, lists, loads and deletes
  and does **not** validate - work in progress is exactly what someone wants to store. Neither
  module imports the other's collaborators.
- The wire format is the canonical project document - the JSON form of `dps.project.yaml`, the one
  `docs/reference/project-model.schema.json` describes. There is no API-specific project type, so a
  document saved by the CLI is readable here with no translation (ADR-0003, ADR-0004).
- One error body shape (`error`, `message`, `detail`) for **every** non-2xx response, forwarding the
  message the core already wrote rather than replacing it with "Not Found". Route handlers catch
  nothing; `DpsError` propagates to app-level exception handlers. The single exception is
  `project_from_body`, a dependency rather than a per-route `try`/`except`, so a route that forgets
  to handle a malformed document cannot exist.
- A committed OpenAPI schema (`docs/reference/openapi.json`) with a drift check
  (`scripts/generate_openapi.py --check`), same arrangement and reason as the project-model schema:
  a published interface belongs in the diff that changes it. 7 paths; nothing in the schema depends
  on the machine that generated it.
- `dps serve [--host] [--port] [--reload] [--database-url]`, binding loopback by default and
  warning on a public bind because nothing in the API is authenticated (including `DELETE`). With no
  `$DPS_DATABASE_URL`, the operations endpoints still serve and the persistence endpoints return 503
  - two thirds of the API needs no database, and refusing to start would take them down with it.
- `create_app(repository=..., registry=...)` replaces both dependencies outright, which is how the 61
  endpoint and serve tests run with an `InMemoryProjectRepository` and no plugin discovery - no
  database, no port, no installed plugins.
- Dev dependency: `httpx2` (Starlette's `TestClient` needs it).

**Persistence** (`dps-backend`, M6 increment 1)

- New workspace package, depending on `dps-core` only (plus `sqlalchemy`, `alembic` and `asyncpg`).
  Projects are stored as a **document store**: each version is the canonical JSON document
  `project_to_document` already produces, in one JSONB column. There is no components table and no
  connections table (ADR-0012).
- `ProjectRepository` port in `dps.core.ports.projects` - the core's **first async port** - with
  `ProjectVersionInfo`, `ProjectInfo`, and `InMemoryProjectRepository` as the default and test
  double. `ProjectNotFoundError` joins the rest of the core's errors in `dps.core.errors`.
- Storage is **append-only**: every save inserts a new version, nothing updates one, and the only
  delete removes a whole project. Rollback is "load version N and save it", so reverting appends
  rather than destroys.
- Two ways to address a version, because the author's `Project.version` string is deliberately not
  unique while the repository's counter is: `load(name, version)` resolves an ambiguous string to
  the newest match, `load_version(name, version_number)` is the exact address. ADR-0012 gained a
  "Why there are two loads" section - its own rollback story is unimplementable with only the
  first.
- Alembic migrations, reading `$DPS_DATABASE_URL` - the same variable the application reads, so a
  migration cannot run against a different database than the code talks to.
- `dps projects save | list | versions | load | delete`, bridging async to sync with `asyncio.run`
  at the CLI's outermost boundary. `load` writes to stdout unless `-o` is given; `delete` requires
  `--yes`, because there is no soft delete.
- One behavioural contract (`tests/contract/project_repository.py`) run against **every**
  implementation. Column types are dialect-portable, so the SQLAlchemy repository runs that
  contract in-process against SQLite - the same class and the same SQL - and the integration suite
  narrows to what genuinely needs PostgreSQL: JSONB storage, `SELECT ... FOR UPDATE` under
  concurrency, and that the migration matches the ORM (`compare_metadata`).
- CI gained a `postgres:16` service so those PostgreSQL-only assertions run rather than skip.
- Dev dependencies: `pytest-asyncio` (strict mode - an async test says so) and `aiosqlite`.

**Artifact generator** (`dps-generation`)

- New workspace package, depending on `dps-core` only (plus `jinja2` and `pyyaml` for rendering).
  Renders a validated `Project` into Docker Compose via plugin-supplied Jinja2 templates (ADR-0011).
- `TemplateProvider` port in `dps.core.ports.templates` - the fourth port the `Registry` implements
  structally. The generator reaches the plugin world exclusively through this port; it never
  imports the SDK.
- Template/engine split: a plugin template renders only the technology-specific fragment (`image`,
  `command`, technology-specific `environment`); the engine owns `ports`, `volumes`, secret
  placeholders, `deploy.resources`, and `depends_on`, silently overwriting anything a template sets
  under those keys. The model is the source of truth for structural facts.
- `GenerationReport` (artifacts + problems) and `GenerationProblem`, mirroring `ValidationReport`
  in shape. One bad template is a problem, not an exception; dangling `depends_on` entries pointing
  at skipped components are dropped.
- The postgres reference template (`plugins/postgres/templates/docker-compose.yml.j2`), declaring
  `templates.docker-compose` in its manifest.
- `dps generate [FILE] -o DIR` with a hard validation gate (errors block generation, no bypass).
  Output is wholesale overwrite; the directory is created if absent.

**Recommendation engine** (`dps-recommendation`)

- New workspace package, depending on `dps-core` and `dps-validation`. A deterministic recommender
  that turns a `ValidationReport`'s issues into proposed fixes a user can review, accept or
  discard - never a change applied without a human in the loop (ADR-0010).
- `Suggestion`: a `Protocol` over one `Project.with_*` derivation, not a whole candidate project or
  a generic patch. Reviewable one change at a time, and every suggestion is verified by actually
  applying it and re-validating the result - a suggestion that would introduce a new error is
  rejected, never silently offered. Two concrete implementations: `AddConnection` and
  `UpdateComponentTechnology`.
- `RecommendationRule`, structurally identical to a validation rule but proposing instead of
  detecting. `ConnectExistingCounterpart` answers all seven `deps.*` category-level gaps by wiring
  an *existing* component into the missing role - it never invents a new component, since choosing
  a technology for a missing layer is a judgement call the deterministic engine has no basis for.
  `SuggestKnownTechnology` is the one rule allowed to propose a technology swap, and only from an
  unknown technology to an installed one in the same category.
- `Advisor`, a port structurally identical to `RecommendationRule`, reserved for the M10 AI
  copilot. Its output goes through the exact same verify-by-validating gate as a deterministic
  rule's - the AI never edits the model directly, and nothing it proposes is trusted more than a
  rule's own suggestion.
- `RecommendationReport`: three buckets - accepted suggestions, rejections (with the reason), and
  failures (a rule that raised, or a suggestion whose own `apply` raised) - sorted, queryable, and
  never silent about what went wrong.
- `TechnologyCatalog.technologies_in(category)`, so a recommender can answer "what could fill this
  layer" - the one question `profile_for` cannot.

**CLI**

- `dps recommend [FILE]` - every open suggestion, rejection and failure, then a one-line summary.
  `--accept ID` applies one suggestion and saves the project (`-o FILE` to save elsewhere); not
  applying is how you reject one.

**Architecture**

- ADR-0010: recommendation representation - a `Suggestion` as one `with_*` derivation, verified by
  re-validating the candidate it produces.

**Validation engine** (`dps-validation`)

- New workspace package, depending on `dps-core` **only**. Settings schemas and
  plugin-contributed rules arrive through ports the core declares and the plugin registry
  implements, which is what makes those ports load-bearing rather than ceremonial (ADR-0008).
- Eleven rules across structure (`graph.cycle`, `graph.isolated-component`), layers (the
  category-level `deps.*` set), host ports, technologies and settings, plus whatever plugins
  contribute. Each is a small, independently testable object with a stable id.
- The charter's examples turn out not to be about technologies: "Kafka without consumers" is *a
  streaming component with no inbound reader*, equally true of Kinesis and Pulsar. Keyed on
  `StackCategory`, they work before any plugin exists. There is deliberately no
  `rules/postgres.py` - the deviation from the charter's layout is recorded in ADR-0008.
- `ValidationReport`, sorted deterministically so it can be diffed and asserted on.
- A rule that raises becomes an `engine.rule-failed` issue rather than taking down the run -
  including one that raises lazily from a generator.
- Severity policy: errors mean generation would be broken; an incomplete architecture produces
  warnings, because an engine that errors on every unfinished edge gets routed around.

**Capability modules** (`dps-plugin-sdk`)

- `python_module` is now loaded. Resolution prefers `<plugin_dir>/<module>.py`, falling back to an
  installed module - so code is not a privilege of pip-installed plugins and "a plugin is a
  directory" survives (ADR-0009).
- `PluginRules.validate` widened to take a `RuleContext` carrying the project, its graph and the
  catalog. The contract ADR-0006 reserved was component-only, which would have made plugins unable
  to say anything about their neighbours.
- Six distinct failure modes, each with its own message. At the registry boundary they become
  issues attributed to the component, never exceptions.
- `plugins/dbt`, the second reference plugin and the first with code.

**CLI**

- `dps validate [FILE]` - issues grouped by component, remedy on its own line, exit 1 on errors.
  `--warnings-as-errors` for CI.

**Core**

- `dps.core.issues` with `Issue` and `Severity`: one vocabulary for "something is wrong with this
  project", shared by the settings port, the engine, plugin rules and the CLI. `SettingsIssue`
  folds into it.
- `ProjectGraph.cycle()`, returning the cycle as data rather than requiring a caught exception.
- `ComponentRuleProvider` port, plus `RuleContext` and `NoComponentRules`.

**Architecture**

- ADR-0008: the validation engine.
- ADR-0009: the capability module contract, superseding that section of ADR-0006.

### Added (M2)

**Plugin SDK** (`dps-plugin-sdk`)

- New workspace package `dps-plugin-sdk` (distribution `dps-plugin-sdk`, import package
  `dps.plugin_sdk`), depending on `dps-core` and `jsonschema`. The `jsonschema` dependency lives in
  the SDK, not in the core, to keep the core dependency-light (ADR-0002, ADR-0006).
- **Plugin manifest** (`plugin.yaml`): the authors' contract. Versioned (`manifest_version: 1`),
  with strict `category` validation, an open-enum `profile`, forward-compat `requires_dps`,
  inline-or-path `settings_schema`, reserved `python_module`, and path-referenced `templates`.
  Path confinement is field-agnostic: every path-referenced field resolves inside the plugin
  directory, rejecting `..`, absolute paths, and escaping symlinks.
- **Discovery**, one model and two locations behind a single `PluginSource`:
  `FilesystemSource` (scans `./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH`) and
  `EntryPointSource` (reads the `dps.plugins` entry-point group).
- **Registry**: collects plugins from sources, resolves conflicts (filesystem wins, loudly - never
  silent), and implements the two core ports - `SettingsSchemaResolver` (real settings validation
  via JSON Schema, replacing `PermissiveSettingsResolver`) and `TechnologyCatalog` (projects a
  plugin to a `TechnologyProfile` for the recommendation/validation engines). `--strict-plugins`
  turns shadowing into a hard error for CI determinism.
- **Capability module contract**: the `PluginRules` Protocol and `get_rules()` factory, reserved in
  M2 (loading implemented in M3, the validation milestone). Validation-only - no lifecycle hooks.
- **Never silent**: a broken manifest, an unimportable entry point, a path-escape rejection or an
  unreadable settings schema becomes a reported `PluginLoadFailure` rather than a skipped plugin.
  A declared-but-unreadable schema is an error, not an absent schema - otherwise a typo in a
  filename would silently restore permissive validation for one technology.
- **`requires_dps` is enforced**, not merely recorded: a PEP 440 specifier checked against the
  running DPS, refusing a plugin that needs a newer build with a message that says so.
- Structured error hierarchy (`PluginSdkError`, `InvalidManifestError`, `UnknownCategoryError`,
  `ManifestPathEscapeError`, `InvalidSettingsSchemaError`, `IncompatiblePluginError`,
  `StrictModeError`, `DuplicatePluginError`), each explaining *why*.
- `plugins/postgres`, the reference plugin: a manifest and a settings schema, no Python at all.
  Pinned by the integration suite, so it cannot drift from the code.

**CLI** (`dps-cli`)

- New workspace package `dps-cli` (distribution `dps-cli`, import package `dps.cli`), depending on
  `dps-core` and `dps-plugin-sdk`. Ships the `dps` command via `[project.scripts]`.
- `dps plugins list` - discovered plugins, their source, and any shadowing. Load failures and
  warnings are reported on stderr.
- `dps plugins show NAME` - one plugin's manifest.
- `dps plugins lint` - every load failure and warning, exiting non-zero if there was one. This is
  the reporting ADR-0006 relies on to keep the open `profile` enum from fragmenting unnoticed.
- `--plugin-path DIR` (repeatable) and `--strict-plugins` on every subcommand. Strict mode covers
  load failures as well as name conflicts.

**Core** (`dps-core`)

- `StackCategory` gains `DATA_QUALITY` (ADR-0007). The honest home for separately-deployed quality
  services (Great Expectations, Soda). dbt tests are a capability of the dbt plugin, not a
  data-quality component.
- New port `TechnologyCatalog` and value types `TechnologyProfile` and `DeploymentProfile` (open
  enum: `oltp`, `olap`). Core knows a *projection* of a plugin, never a plugin itself (ADR-0006).
  `PermissiveTechnologyCatalog` is the default until the registry is wired in.

**Architecture**

- ADR-0006: Plugin discovery, manifest, and capability model.
- ADR-0007: Add `DATA_QUALITY` to `StackCategory`.

**Documentation**

- `docs/plugin-sdk/` and `docs/cli/`, each with the mandated six documents.
- ADR-0006 gains an "Implementation notes (M2)" section recording what building it revealed:
  strict mode's widened scope, twice-checked path confinement, unreadable schemas as errors, and
  retained `profile_raw`.

### Changed

- `make test` enforces the coverage floor **per package** as well as in total. A single global
  floor let `dps.core` at 100% mask `dps.plugin_sdk.sources` at 55%, and the gate stayed green.

### Fixed

Found by review before release, so no released version carries them:

- Filesystem-vs-filesystem plugin precedence sorted alphabetically by absolute path, so
  `~/.dps/plugins` beat a project-local `./plugins` - backwards from the reason filesystem
  discovery exists. Precedence now follows search-path order via a stable sort on `PluginOrigin`.
- Path confinement was checked when the manifest was parsed but not when a path was read, leaving
  a window in which a symlink swapped afterwards escaped the plugin directory.
- `validate_settings` returned "no problems" for an unknown technology, so a typo in
  `Component.technology` read as success. It now returns an issue.

### Notes

646 tests, coverage enforced per package (90% floor, comfortably exceeded). Six distributions in
one uv workspace (`dps-core`, `dps-plugin-sdk`, `dps-validation`, `dps-recommendation`,
`dps-generation`, `dps-cli`), all under the `dps` PEP 420 namespace. The test tree is now a
package, so shared builders are imported and type-checked like any other module.

## [0.2.0] - 2026-08-02

Milestone **M1 - Canonical Project Model**, together with the toolchain M0 left unfinished.

### Added

**Canonical Project Model** (`dps-core`)

- `Project` aggregate root with immutable derivations (`with_component`,
  `with_updated_component`, `without_component`, `with_connection`, `without_connection`,
  `with_environment`, `without_environment`). Every derivation re-runs every invariant.
- `Component`, `Connection`, `Environment`, `ResourceRequest`, `Volume`, `PortBinding`,
  `SecretRef` - all frozen, strict, and free of any technology-specific knowledge.
- Closed vocabularies: `StackCategory` (the 13 charter categories), `ConnectionRole`,
  `ExposureKind`, `EnvironmentKind`.
- `ProjectGraph`: derived adjacency, startup ordering with deterministic tie-breaking, and cycle
  detection that names the components involved.
- Project invariants enforced on construction and on every derivation: unique component ids, no
  dangling connection endpoints, no duplicate edges, no self-connections, unique environment names.
- `SecretRef` carries a key and a description and **no value field**, so a project file has
  nowhere to put a credential.

**Serialization**

- Canonical YAML format with deterministic, byte-stable output; JSON supported for API payloads.
- `schema_version` and a migration registry, shipped empty at version 1.
- JSON Schema generated from the model, committed at
  `docs/reference/project-model.schema.json`, and enforced by CI.

**Plugin seam**

- `SettingsSchemaResolver` Protocol and `SettingsIssue`, the port M2's plugin registry will
  implement. `PermissiveSettingsResolver` is the default until then.

**Toolchain and quality gates**

- uv workspace; `dps-core` published from `core/` as the PEP 420 namespace package `dps.core`.
- ruff (lint and format), mypy strict, pytest with branch coverage, hypothesis.
- `make check` reproduces CI exactly; `.pre-commit-config.yaml` mirrors it.
- GitHub Actions: lint, strict type check, tests on Python 3.12 and 3.13, and a schema-drift check.

**Documentation**

- ADR-0001 rewritten to the mandated shape; ADR-0002 (packaging), ADR-0003 (project model),
  ADR-0004 (file format and versioning) and ADR-0005 (toolchain) added, with a real ADR index.
- Module documentation under `docs/project-model/`: overview, architecture, api, sequence,
  limitations, future-work.
- A worked example project at `docs/examples/minimal-lakehouse.yaml`, exercised by the integration
  suite so it cannot drift from the model.

### Changed

- `docs/architecture/04-project-model.md` expanded from a stub to a real specification.
- `README.md` now documents real commands; `CLAUDE.md` no longer states that no build, lint or test
  command exists.
- **Formatting is `ruff format`, not `black`.** The charter names both; running two formatters over
  the same files is a standing source of CI churn. Recorded in ADR-0005.

### Fixed

- Text containing C0/C1 control characters or Unicode line/paragraph separators is now rejected on
  construction. YAML either refuses these or silently rewrites them as newlines, so a model holding
  one could previously be saved and reloaded as something different. Found by the property-based
  round-trip test.

### Notes

211 tests, 100% branch coverage on `dps.core`. No known technical debt.

## [0.1.0] - 2026-08-02

### Added

- Initial repository bootstrap: directory skeleton, governance documents, and architecture
  document stubs.

[0.2.0]: https://github.com/dps/data-platform-studio/releases/tag/v0.2.0
[0.1.0]: https://github.com/dps/data-platform-studio/releases/tag/v0.1.0
