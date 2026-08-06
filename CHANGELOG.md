# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Milestones **M2 - Plugin SDK** and **M3 - Validation**.

### Added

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

510 tests, 99% branch coverage, enforced per package. Four distributions in one uv workspace
(`dps-core`, `dps-plugin-sdk`, `dps-validation`, `dps-cli`), all under the `dps` PEP 420
namespace. The test tree is now a package, so shared builders are imported and type-checked like
any other module.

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
