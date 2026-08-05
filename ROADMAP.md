# Roadmap

Milestones are sequenced so that each one has something real to build on. Check where a request
falls here before building something that depends on a milestone that has not happened yet.

| | Milestone | Status | Delivers |
|---|---|---|---|
| **M0** | Governance | ✅ Done (0.2.0) | Repository structure, ADR discipline, toolchain, CI, quality gates |
| **M1** | Project Model | ✅ Done (0.2.0) | Canonical Project Model, file format, schema versioning, plugin seam |
| **M2** | Plugin SDK | ✅ Done (unreleased) | Plugin discovery, manifest, registry, settings schemas, CLI |
| **M3** | Validation | ▶ Next | Compatibility rules that explain *why* an architecture is invalid |
| **M4** | Recommendation | Planned | Deterministic rule engine, then the AI architectural advisor |
| **M5** | Artifact Generator | Planned | Jinja2 templates: Compose, Helm, Terraform, dbt, DAGs, docs, diagrams |
| **M6** | Backend | Planned | FastAPI service, PostgreSQL persistence, project versioning |
| **M7** | Wizard | Planned | Guided UI for beginners |
| **M8** | Canvas | Planned | React Flow canvas for experienced users |
| **M9** | Deployment | Planned | Incremental, Docker-first deployment |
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

Deferred to later milestones: the first reference plugins (Postgres, Airflow, Kafka, dbt) and the
plugin authoring guide. These land as the proof stack is phased in (Postgres + dbt first).

258 tests, 92% branch coverage. See
[ADR-0006](docs/architecture/ADR/ADR-0006-plugin-model.md) and
[ADR-0007](docs/architecture/ADR/ADR-0007-data-quality-category.md).

## Deferred, with a reason

These are known gaps that are waiting on something specific rather than on time:

- **Per-environment component overrides** - needs an ADR on merge semantics before it is written
  ([future-work](docs/project-model/future-work.md))
- **Typed project diffing** - waiting on a concrete consumer, so its shape is not guessed
- **Publishing `dps-core` to PyPI** - waiting on M2 exercising the model enough to trust its
  stability
