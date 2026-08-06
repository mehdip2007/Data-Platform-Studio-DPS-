# AGENT.md

## Mission

Data Platform Studio (DPS) AI Constitution. This file takes precedence over general habits. It is
updated at the end of every milestone and is the fastest way to recover context.

---

## Current state

| | |
|---|---|
| **Architecture version** | 0.2.0 |
| **Current phase** | M4 - Recommendation (not started) |
| **Last completed** | M3 - Validation |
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

### Not yet built

Recommendation (M4), generators (M5), backend and persistence (M6), any frontend (M7, M8),
deployment (M9).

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

## Upcoming milestone: M4 - Recommendation

Two layers, per the charter: a deterministic rule engine first, then the AI architectural advisor
on top. The AI never edits deployment files - it proposes changes to the project model, and the
deterministic layer validates every suggestion.

M3 left the input ready. Every `Issue` carries a `remedy` in prose, and several rules know exactly
what the fix is; M4's job is turning that into a *proposed change to the model* a user can review,
accept or discard. The immutable model makes the natural shape "derive a candidate project and diff
it" - which is also the point at which typed project diffing stops being speculative and gets a
concrete consumer.

Worth settling early: whether a recommendation is a `Project` or a patch. A patch is reviewable one
change at a time, which is what the AI advisor needs; a whole project is simpler and loses that.
