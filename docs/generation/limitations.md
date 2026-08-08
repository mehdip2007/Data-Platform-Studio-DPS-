# Artifact Generator - Known Limitations

What the generator deliberately does not do, and what it cannot do yet.

## By design

### Wholesale overwrite

`dps generate` writes every artifact into `-o DIR`, creating the directory if it does not exist
and overwriting existing files without inspection. There is no diffing, no refusal to overwrite
unknown files, and no `--force` flag. The output directory is a generated artifact, not a
workspace. See [ADR-0011](../architecture/ADR/ADR-0011-artifact-generation.md).

### One flat network

All services are placed on a single flat Compose network. A project that models network isolation
(a DMZ zone, a separate streaming backbone) cannot express it in the generated output. Per-
connection network segmentation is a model question before it is a generator question.

### The hard validation gate has no bypass

`dps generate` refuses to run if the `Validator` reports errors. There is no `--force`. The fix
for a project with errors is to fix the project, not to bypass the gate that says the output would
be broken. See [ADR-0011](../architecture/ADR/ADR-0011-artifact-generation.md).

### The engine silently overwrites structural keys

If a plugin template sets `ports`, `volumes`, `deploy`, or `depends_on`, the engine replaces them
with the model-derived values. The template author gets no warning. This is deliberate: the model
is the source of truth for structural facts, and a template that disagrees is wrong by definition.

## Current limits

### Docker Compose only

M5 renders exactly one target. Helm is M9; Terraform, dbt profiles, Airflow DAGs, and diagrams are
later milestones. The architecture supports multiple targets (each is a new manifest key and
template), but only `docker-compose` exists today.

### No `.env.example` generation

Secret references become `KEY=${KEY}` placeholders in the service environment, but no companion
`.env.example` listing the keys the generated Compose expects is produced. A user has to read the
file to discover what to set.

### Environment must be a YAML sequence of `KEY=value` strings

A plugin template's `environment` entries must be rendered as a YAML sequence of `KEY=value`
strings (e.g. `- MAX_CONNECTIONS=200`), not as a mapping. The engine appends secret placeholders
to this list. A template that renders a mapping under `environment` is not validated against this
convention in M5.

## Not defects

- **No diff-aware output.** Wholesale overwrite is an M5 simplicity decision, not a permanent
  constraint. Diff-aware output and `--force` are a future consideration
  ([future-work](future-work.md)).
- **No Helm/Terraform/DAGs.** These are later milestones, not missing features
  ([ROADMAP](../../ROADMAP.md)).
- **No healthcheck synthesis.** Docker Compose supports `healthcheck`, and the model has no field
  for it. Adding one is a model decision, not a generator gap.
