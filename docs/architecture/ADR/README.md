# Architecture Decision Records

Every architectural decision in DPS is recorded here. Architecture is never changed silently: if a
change alters the project structure, a module boundary, a dependency direction, or a format that
outlives a single release, it needs an ADR.

## Index

| ADR | Title | Status | Milestone |
|---|---|---|---|
| [0001](ADR-0001-clean-architecture.md) | Clean Architecture with dependency inversion | Accepted | M0 |
| [0002](ADR-0002-monorepo-and-packaging.md) | Monorepo layout and Python packaging | Accepted | M1 |
| [0003](ADR-0003-canonical-project-model.md) | The Canonical Project Model | Accepted | M1 |
| [0004](ADR-0004-serialization-and-schema-versioning.md) | Project file format and schema versioning | Accepted | M1 |
| [0005](ADR-0005-tooling-and-quality-gates.md) | Toolchain and quality gates | Accepted | M1 |
| [0006](ADR-0006-plugin-model.md) | Plugin discovery, manifest, and capability model | Accepted (capability section superseded by 0009) | M2 |
| [0007](ADR-0007-data-quality-category.md) | Add `DATA_QUALITY` to `StackCategory` | Accepted | M2 |
| [0008](ADR-0008-validation-engine.md) | The validation engine | Accepted | M3 |
| [0009](ADR-0009-capability-module-contract.md) | The capability module contract | Accepted | M3 |
| [0010](ADR-0010-recommendation-representation.md) | Recommendation representation and the deterministic recommender | Accepted | M4 |
| [0011](ADR-0011-artifact-generation.md) | Artifact generation: Docker Compose scope, the TemplateProvider port, and wholesale-overwrite output | Accepted | M5 |
| [0012](ADR-0012-project-persistence.md) | Project persistence: document store, append-only versioning, the ProjectRepository port | Accepted | M6 |
| [0013](ADR-0013-http-api.md) | The HTTP API: stateless operations over a submitted project, persistence as its own surface | Accepted | M6 |
| [0014](ADR-0014-frontend-stack.md) | The frontend stack: Vite, React and TypeScript | Accepted | M7 |
| [0015](ADR-0015-applying-a-suggestion.md) | Applying a suggestion is a server operation | Accepted | M7 |
| [0016](ADR-0016-optimistic-concurrency.md) | Optimistic concurrency on save: If-Match, and a 409 that explains itself | Accepted | M7 |
| [0017](ADR-0017-technology-catalog-over-http.md) | The technology catalog over HTTP, for schema-driven settings | Accepted | M7 |
| [0018](ADR-0018-serving-the-built-wizard.md) | `dps serve` serves the built Wizard | Accepted | M7 |
| [0019](ADR-0019-canvas-layout-in-metadata.md) | Canvas layout lives in `metadata.canvas` | Accepted | M8 |
| [0020](ADR-0020-the-canvas.md) | The Canvas: React Flow over the shared draft | Accepted | M8 |
| [0021](ADR-0021-deployment-from-the-cli.md) | Deployment runs Docker Compose, from the CLI only | Accepted | M9 |
| [0022](ADR-0022-health-endpoints.md) | Health endpoints: liveness without the database, readiness with it | Accepted | M9 |

## Writing one

File name: `ADR-NNNN-short-slug.md`, with `NNNN` the next unused number. Numbers are assigned in
the order decisions are made and are never reused, even if an ADR is later superseded.

Every ADR contains these sections, in this order:

- **Status** - Proposed, Accepted, Superseded by ADR-NNNN, or Deprecated. Include the date.
- **Context** - the forces at play. What made this a decision rather than an obvious default.
- **Decision** - what was chosen, stated so a reader can act on it.
- **Alternatives considered** - what else was on the table and why it lost. An ADR with no
  alternatives is a note, not a decision record.
- **Consequences** - what this makes easy, what it makes hard, and what it costs. Include the
  costs; an ADR that lists only benefits is not being honest.
- **Future considerations** - what is deliberately deferred, and what would reopen this decision.

Superseding an ADR does not mean editing it. Write a new one, and set the old one's status to
"Superseded by ADR-NNNN" with a link. The record of what was believed, and why, is the point.

Add the new ADR to the index above in the same commit.
