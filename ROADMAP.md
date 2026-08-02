# Roadmap

Milestones are sequenced so that each one has something real to build on. Check where a request
falls here before building something that depends on a milestone that has not happened yet.

| | Milestone | Status | Delivers |
|---|---|---|---|
| **M0** | Governance | ✅ Done (0.2.0) | Repository structure, ADR discipline, toolchain, CI, quality gates |
| **M1** | Project Model | ✅ Done (0.2.0) | Canonical Project Model, file format, schema versioning, plugin seam |
| **M2** | Plugin SDK | ▶ Next | Plugin discovery, metadata, settings schemas, the first real plugins |
| **M3** | Validation | Planned | Compatibility rules that explain *why* an architecture is invalid |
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

## Next: M2 - Plugin SDK

Every supported technology becomes an isolated plugin owning its own metadata, questions,
validation rules, dependencies, templates, documentation, starter code and health checks. No
technology-specific logic belongs in the core.

Scope:

- Plugin discovery through entry points, so a plugin can live outside this repository
- Plugin metadata and lifecycle
- An implementation of `dps.core.ports.settings_schema.SettingsSchemaResolver`, replacing the
  permissive default
- How a plugin declares its settings schema - **needs an ADR**; it determines what writing a
  plugin feels like
- The first reference plugins, chosen to cover different stack categories
- A plugin authoring guide

Depends on M1. Blocks M3, M4 and M5, all of which need to ask a plugin what it supports.

## Deferred, with a reason

These are known gaps that are waiting on something specific rather than on time:

- **Per-environment component overrides** - needs an ADR on merge semantics before it is written
  ([future-work](docs/project-model/future-work.md))
- **Typed project diffing** - waiting on a concrete consumer, so its shape is not guessed
- **Publishing `dps-core` to PyPI** - waiting on M2 exercising the model enough to trust its
  stability
