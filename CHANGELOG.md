# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

Milestone **M2 - Plugin SDK**.

### Added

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
- Structured error hierarchy (`PluginSdkError`, `InvalidManifestError`, `UnknownCategoryError`,
  `ManifestPathEscapeError`, `DuplicatePluginError`), each explaining *why*.

**CLI** (`dps-cli`)

- New workspace package `dps-cli` (distribution `dps-cli`, import package `dps.cli`), depending on
  `dps-core` and `dps-plugin-sdk`. Ships the `dps` command via `[project.scripts]`.
- `dps plugins list` - list discovered plugins, their source, and any shadowing.
- `dps plugins show NAME` - print one plugin's manifest.
- `--strict-plugins` flag on both subcommands for CI determinism.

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

### Notes

258 tests, 92% branch coverage. Three distributions in one uv workspace
(`dps-core`, `dps-plugin-sdk`, `dps-cli`), all under the `dps` PEP 420 namespace.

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
