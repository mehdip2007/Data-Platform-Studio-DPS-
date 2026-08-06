# Roadmap

Milestones are sequenced so that each one has something real to build on. Check where a request
falls here before building something that depends on a milestone that has not happened yet.

| | Milestone | Status | Delivers |
|---|---|---|---|
| **M0** | Governance | ✅ Done (0.2.0) | Repository structure, ADR discipline, toolchain, CI, quality gates |
| **M1** | Project Model | ✅ Done (0.2.0) | Canonical Project Model, file format, schema versioning, plugin seam |
| **M2** | Plugin SDK | ✅ Done (unreleased) | Plugin discovery, manifest, registry, settings schemas, CLI |
| **M3** | Validation | ✅ Done (unreleased) | Compatibility rules that explain *why* an architecture is invalid |
| **M4** | Recommendation | ▶ Next | Deterministic rule engine, then the AI architectural advisor |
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

## Next: M4 - Recommendation

Two layers, per the charter. A **deterministic rule engine** using compatibility rules, and an **AI
architectural advisor** on top of it. The AI never edits deployment files: it edits the project
model, and the deterministic layer validates every suggestion it makes.

M3 left the input ready. Every issue carries a `remedy` in prose, and several rules know exactly
what the fix is; M4 turns that into a proposed change to the model a user can review, accept or
discard.

Scope:

- A deterministic recommender over the validation report and the technology catalog: given what is
  wrong and what plugins exist, propose the components and connections that would fix it
- A representation for a proposal. **The open question:** a whole candidate `Project`, or a patch?
  A patch is reviewable one change at a time, which is what the advisor needs; a project is simpler
  and loses that. This is where typed project diffing stops being speculative and gets a consumer.
- `dps recommend`, and an accept/reject flow
- The AI layer behind a port, so the deterministic engine works without it

Depends on M3. Blocks nothing structurally, but M7's Wizard is much weaker without it.

## Deferred, with a reason

These are known gaps that are waiting on something specific rather than on time:

- **Per-environment component overrides** - needs an ADR on merge semantics before it is written
  ([future-work](docs/project-model/future-work.md))
- **Typed project diffing** - waiting on a concrete consumer, so its shape is not guessed
- **Publishing `dps-core` and `dps-plugin-sdk` to PyPI** - the gate on third-party plugins
  existing at all, waiting on the manifest format holding still across a few more plugins
- **The plugin authoring guide** - waiting on a second and third plugin, so it documents what was
  actually confusing rather than what seems likely to be
  ([future-work](docs/plugin-sdk/future-work.md))
