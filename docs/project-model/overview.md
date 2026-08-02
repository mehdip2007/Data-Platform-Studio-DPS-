# Project Model - Overview

The Canonical Project Model is the single source of truth for a data platform. Everything DPS
produces - validation results, recommendations, Docker Compose, Helm values, Terraform, dbt
profiles, diagrams, documentation - is derived from a `Project` and from nothing else.

Nothing bypasses it. The Wizard and the Canvas are two front-ends over the same model; the AI
advisor edits the model, never the generated files.

## What a project is

```
Project
├── name, display_name, description, version
├── schema_version          the document format version
├── components []           the technologies in the platform
│   ├── id                  primary key; used verbatim in generated artifacts
│   ├── technology          which plugin owns this component
│   ├── category            which layer of the platform it is
│   ├── settings            plugin-owned configuration, opaque to the core
│   ├── resources           cpu / memory / replicas
│   ├── volumes []          durable storage
│   ├── ports []            what it listens on
│   └── secrets []          references only - never values
├── connections []          directed edges: source *uses* target, with a role
├── environments []         deployment targets
└── metadata                free-form annotations
```

`Project.graph` derives the topology from that: adjacency, startup order, cycle detection.

## Five properties worth knowing

**It is immutable.** Editing a project means deriving a new one. `project.with_component(...)`
returns a new `Project` and re-runs every invariant; the original is untouched. This is what makes
speculative edits, undo and architecture diffing straightforward rather than bookkeeping.

**It never names a technology.** `Component.technology` is a string the core does not interpret,
and `Component.settings` is data the core does not read. Adding Postgres support means writing a
Postgres plugin, not editing the core.

**It cannot hold a secret.** `SecretRef` has a key and a description and no value field. A project
file is meant to be committed, so the model gives credentials nowhere to go.

**It always round-trips.** Anything the model accepts can be written to a project file and read
back identical. This is enforced by property-based tests, and it is why the model rejects text -
control characters, Unicode line separators - that YAML would silently rewrite.

**Invalid projects do not exist.** A component id cannot be duplicated, a connection cannot point
at a component that is not there, a component cannot connect to itself. These are checked on
construction and on every derivation, so no consumer has to defend against a malformed project.

## A complete example

```python
from dps.core.model import Component, Connection, ConnectionRole, Project, StackCategory
from dps.core.serialization import dump_project

project = (
    Project(name="analytics", display_name="Analytics Platform")
    .with_component(
        Component(
            id="minio",
            technology="minio",
            category=StackCategory.STORAGE,
            settings={"buckets": ["raw", "curated"]},
        )
    )
    .with_component(Component(id="spark", technology="spark", category=StackCategory.PROCESSING))
    .with_connection(Connection(source="spark", target="minio", role=ConnectionRole.WRITES_TO))
)

project.graph.topological_order()  # ('minio', 'spark') - startup order
print(dump_project(project))  # the canonical project file
```

A larger, realistic project is committed at
[`docs/examples/minimal-lakehouse.yaml`](../examples/minimal-lakehouse.yaml) and is exercised by
the integration test suite, so it cannot drift from the model.

## Where to go next

- [architecture.md](architecture.md) - how the module is put together and why
- [api.md](api.md) - the public surface
- [sequence.md](sequence.md) - how a project is loaded, edited and saved
- [limitations.md](limitations.md) - what it deliberately does not do yet
- [future-work.md](future-work.md) - what comes next and what it is waiting on
- [ADR-0003](../architecture/ADR/ADR-0003-canonical-project-model.md) - the decisions behind all
  of this
