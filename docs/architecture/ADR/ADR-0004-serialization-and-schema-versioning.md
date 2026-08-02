# ADR-0004: Project file format and schema versioning

## Status

Accepted (2026-08-02, M1).

## Context

Projects are Git-native: a project file is committed, reviewed in a pull request, branched and
merged. It is also the artefact that outlives the DPS build that wrote it - a user may open a
two-year-old project with a current DPS.

That gives the format two jobs that are usually treated as afterthoughts: it must be pleasant to
read in a diff, and it must be upgradeable.

## Decision

### YAML is canonical; JSON is supported

`dump_project` produces YAML. `load_project_text` reads either, because YAML is a superset of
JSON. `dump_project_json` exists for API payloads, where readability is not the point.
`save_project` picks by file extension.

### Output is deterministic and terse

- Key order is the model's field declaration order, never alphabetical - `name` before
  `components` reads the way a person thinks about a platform.
- Defaults and `None` are omitted, so a project file states only what its author actually decided.
- Block style, no flow collections, no sorting.

Two runs on the same project produce byte-identical files. A regenerated project file therefore
shows a diff only where the architecture changed. This is asserted by test, including a
property-based check over generated projects.

### `schema_version` is an integer, written first, always

It is the one field exempt from the omit-defaults rule. A document that does not declare its
version cannot be migrated reliably, and the cost of always writing one integer is nil.

### Migrations upgrade documents, never models

`dps.core.serialization.migrations` holds a registry of one-version-at-a-time upgrade functions
and a `migrate()` that walks the chain. Migrations operate on plain documents: a
`Project` instance can only represent the *current* schema, so once a document has been parsed it
is already too late.

The registry ships empty at version 1. That is the point - the mechanism exists before it is
needed, because retrofitting versioning after users have files is the expensive version of this
problem.

Unreadable versions fail loudly and differently depending on direction: a newer document says
"upgrade DPS"; an older one with no migration path says so explicitly.

### The JSON Schema is generated and CI-enforced

`docs/reference/project-model.schema.json` is generated from the model, committed, and checked in
CI. A published schema that has quietly fallen behind the code is worse than no schema at all.
It also makes hand-editing bearable: editors that understand `$schema` give completion from it.

## Alternatives considered

**JSON as the canonical format.** No ambiguity, no significant whitespace, no YAML surprises like
Norway-problem booleans. Rejected on the primary use case: JSON diffs badly, has no comments, and
a project file is meant to be reviewed by a human.

**TOML.** Excellent for flat configuration. Rejected: the model is a nested document with lists of
objects, which TOML expresses awkwardly.

**Alphabetically sorted keys.** Trivially deterministic. Rejected because it separates fields that
belong together and buries `name` in the middle of the file. Declaration order is equally
deterministic and far more readable.

**Emitting all defaults explicitly.** Self-documenting; a reader sees every knob. Rejected: it
triples the file size, and every default change in DPS becomes a diff in every project file.

**Semantic version string** (`apiVersion: dps.dev/v1alpha1`, Kubernetes style). Familiar and
expressive. Rejected as more machinery than the problem needs: an integer sequences a migration
chain unambiguously, and there is only one chain.

**Deferring versioning until the format changes.** The most common choice and the one that always
costs the most later.

## Consequences

- A project file is reviewable: `git diff` on one shows architecture changes, not formatting
  churn.
- Round-trip fidelity is a tested property, not an assumption - which is how the control-character
  limitation in [ADR-0003](ADR-0003-canonical-project-model.md) was found.
- Every future breaking model change must ship with a migration and a `SCHEMA_VERSION` bump. This
  is a real ongoing cost and is the intended one.
- Comments in a hand-edited project file are lost on regeneration, because PyYAML's safe loader
  discards them. Documented as a limitation.

## Future considerations

- **Comment preservation** would need a round-tripping YAML library (`ruamel.yaml`). Worth
  revisiting only if users report it; it adds a dependency to the core, which ADR-0002 keeps
  deliberately thin.
- **Publishing the schema** at the `$id` URL, so editors can fetch it without a local checkout.
- **A `dps migrate` command** once a second schema version exists, so upgrades are explicit rather
  than silent on load.
- **Multi-document files** (several projects in one file) are not supported and should stay
  unsupported: one project, one file, one review.
