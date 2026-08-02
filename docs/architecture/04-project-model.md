# Canonical Project Model

**Status: implemented (M1).** Full module documentation lives in
[docs/project-model/](../project-model/overview.md); the decisions behind it are recorded in
[ADR-0003](ADR/ADR-0003-canonical-project-model.md) and
[ADR-0004](ADR/ADR-0004-serialization-and-schema-versioning.md).

## Role in the system

One model is the single source of truth for a data platform. Validation, recommendation, artifact
generation, deployment and documentation are all *consumers* of it; the Wizard and the Canvas are
two front-ends over it. Nothing bypasses it, and no fact about an architecture may first exist
anywhere else.

```
UI -> API -> Core -> Project Model -> Validation -> Recommendation -> Artifact Generator -> Deployment
                          ^                                                                    |
                          +-------------------- everything reads from here --------------------+
```

## The shape

A `Project` has a name and a version, and holds **components**, **connections** between them, and
**environments** to deploy to. A component names the plugin that owns it, the stack category it
belongs to, and its resources, volumes, ports and secret references. A connection is a directed,
role-bearing edge: `source` uses `target`.

`Project.graph` derives the topology - adjacency, startup order, cycle detection - from those two
collections.

## The four properties everything else depends on

**Immutable.** Editing derives a new project; the original is untouched. This is what makes
speculative edits, undo and architecture diffing straightforward rather than bookkeeping.

**Technology-agnostic.** The core names no technology. `Component.technology` is a plugin
reference the core does not interpret, and `Component.settings` is data the core does not read.
Adding a technology means shipping a plugin, never editing the core.

**Round-trips exactly.** Anything the model accepts can be written to a project file and read back
identical - enforced by property-based tests, and the reason the model rejects text that YAML
would silently rewrite.

**Always valid.** Duplicate ids, dangling connections and self-edges are rejected on construction
and on every derivation, so no consumer has to defend against a malformed project.

## Where it lives

`core/src/dps/core/model/`, published as `dps-core`. Import from `dps.core.model` and
`dps.core.serialization`.

The canonical file format is YAML; see
[ADR-0004](ADR/ADR-0004-serialization-and-schema-versioning.md). A generated JSON Schema is
committed at [`docs/reference/project-model.schema.json`](../reference/project-model.schema.json)
and kept in sync by CI. A worked example is at
[`docs/examples/minimal-lakehouse.yaml`](../examples/minimal-lakehouse.yaml).
