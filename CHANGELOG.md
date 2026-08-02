# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
