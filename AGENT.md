# AGENT.md

## Mission

Data Platform Studio (DPS) AI Constitution. This file takes precedence over general habits. It is
updated at the end of every milestone and is the fastest way to recover context.

---

## Current state

| | |
|---|---|
| **Architecture version** | 0.2.0 |
| **Current phase** | M6 - Backend (increment 1 done, HTTP API in progress) |
| **Last completed** | M6 increment 1 - persistence and versioning |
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
- 🔄 **Backend** (M6, increment 1 of 2) - `dps-backend`, depending on `dps-core` only. Projects are
  persisted as a **document store**: each version is the canonical JSON document the codec already
  writes to a file, in one JSONB column. No components table, no connections table - a second
  mapping would be the second representation of one fact that ADR-0003 rejects. Storage is
  append-only, so rollback is "load version N, save it" rather than a destructive operation.
  `ProjectRepository` in `dps.core.ports.projects` is the core's **first async port**;
  `InMemoryProjectRepository` is its default and test double. It carries two loads because the
  author's version string is deliberately not unique and the repository's counter is:
  `load(name, version)` takes the newest match, `load_version(name, n)` is the exact address that
  rollback needs. `dps projects save|list|versions|load|delete`. Column types are dialect-portable
  so the one behavioural contract runs against SQLite in-process as well as PostgreSQL in CI.
  See ADR-0012. **The FastAPI HTTP server is increment 2**, designed in ADR-0013 and documented in
  `docs/api/`; check whether `dps-api/` exists before telling anyone it is built.

### Not yet built

Any frontend (M7, M8), deployment (M9), the AI copilot itself (M10, behind the `Advisor` port M4
already declares).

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

Plugins: `uv run dps plugins list` / `show NAME` / `lint`.
Validate: `uv run dps validate [FILE]` (`--warnings-as-errors` for CI).

Single test: `uv run pytest tests/unit/core/test_project.py::TestDerivations::test_with_component_revalidates`

---

## Development loop

Plan → Design → Document → Implement → Lint → Type Check → Unit Test → Integration Test →
Refactor → Update Docs → Update ADR → Update ROADMAP and CHANGELOG → Update AGENT → Deploy
milestone → Review → Next milestone

Never skip a stage. Build one module at a time.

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

## In progress: M6 increment 2 - the HTTP API

`dps-api`, the eighth distribution: FastAPI over the `ProjectRepository` and the three engines. The
repository is already async, so there is no bridge on that path; the work is in the HTTP shape -
status codes, error bodies, what a `ProjectNotFoundError` looks like as a 404 - not in the data
access.

**The question increment 1 left open is answered.** validate/recommend/generate take a project **in
the request body** and store nothing; persistence is a separate surface that does not validate.
Recorded in [ADR-0013](docs/architecture/ADR/ADR-0013-http-api.md).

The reasoning, because it will come up again: a user halfway through the Wizard has a draft that
exists nowhere but their browser, and that draft is what they want checked. Operations addressing
only stored projects cannot express a draft - they force a save before a question, which either
fills an append-only history with keystrokes or invents a scratch store. Stored-project variants
remain a strict addition later, if a client shows the re-upload is actually costing something.

Three rules this increment adds, worth knowing before touching `dps-api`:

1. **`routes/operations.py` must not import the repository, and `routes/projects.py` must not
   import a `Validator`.** The separation of the two surfaces is structural on purpose. If those
   modules need each other, ADR-0013 is being reopened.
2. **The wire format is the canonical document.** No API-specific project type, under ADR-0003.
3. **Handlers catch nothing.** A `DpsError` propagates to an app-level exception handler, which
   forwards the message the core already wrote. Per-route `try`/`except` is six chances to forget
   it in the seventh, and a forgotten one is a 500 with a stack trace.

Deferred with reasons: optimistic concurrency (compare-and-swap on `version_number`) - still
waiting, now on nothing but scope, and it is the oldest outstanding item; a health endpoint - M9 is
its consumer; authentication - DPS has no user model anywhere, so adding auth means inventing one,
which is an ADR of its own and probably a milestone of its own.

**Until that lands, this server must not face a network you do not control.** `dps serve` binds
loopback by default for that reason.
