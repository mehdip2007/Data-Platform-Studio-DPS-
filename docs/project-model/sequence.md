# Project Model - Sequences

How the module is actually used, and where each future subsystem plugs in.

## Loading a project file

```mermaid
sequenceDiagram
    participant Caller
    participant codec as serialization.codec
    participant mig as serialization.migrations
    participant Project

    Caller->>codec: load_project("dps.project.yaml")
    codec->>codec: read file, yaml.safe_load
    alt not well-formed, or not a mapping
        codec-->>Caller: ProjectDecodeError
    end
    codec->>mig: migrate(document)
    alt newer than this build, or no path forward
        mig-->>Caller: UnsupportedSchemaVersionError
    end
    mig-->>codec: document at current schema_version
    codec->>Project: model_validate(document)
    Project->>Project: field validation, then invariants
    alt an invariant fails
        Project-->>Caller: ValidationError (explains why)
    end
    Project-->>Caller: Project
```

Migration happens on the **document**, before parsing. A `Project` instance can only represent the
current schema, so once a document has been parsed it is already too late to upgrade it.

## Editing a project

Every edit is a derivation. The original is never touched.

```mermaid
sequenceDiagram
    participant UI as Wizard / Canvas
    participant P0 as Project (before)
    participant P1 as Project (after)

    UI->>P0: with_component(Component(id="kafka", ...))
    P0->>P0: _derive(components=(*existing, kafka))
    P0->>P1: model_validate(...)
    P1->>P1: re-run every invariant
    alt duplicate id, dangling edge, ...
        P1-->>UI: ValidationError
        Note over P0: unchanged - the edit simply did not happen
    end
    P1-->>UI: new Project
    Note over UI: keep it, diff it against P0, or discard it
```

This is what makes speculative edits cheap. A recommendation, an AI suggestion, or a drag on the
canvas produces a candidate project that can be inspected and thrown away with no cleanup.

## Deriving startup order

```mermaid
sequenceDiagram
    participant Gen as Artifact generator (M5)
    participant Project
    participant Graph as ProjectGraph

    Gen->>Project: .graph
    Project->>Graph: ProjectGraph(components, connections)
    Note over Graph: built fresh - cannot be stale
    Gen->>Graph: topological_order()
    Graph->>Graph: Kahn's algorithm, ties broken alphabetically
    alt a cycle exists
        Graph-->>Gen: CyclicDependencyError naming the cycle
    end
    Graph-->>Gen: ("minio", "kafka", "spark", "airflow", ...)
    Gen->>Gen: emit depends_on / initContainers in that order
```

Alphabetical tie-breaking is what makes generated artifacts byte-stable across runs and machines.

## Where the plugin registry plugs in (M2)

The port exists now; the implementation arrives with the plugin SDK.

```mermaid
sequenceDiagram
    participant Caller
    participant Registry as PluginRegistry (M2)
    participant Plugin as dps-plugin-postgres
    participant Component

    Caller->>Component: settings={"max_connections": 200}
    Note over Component: core stores it frozen, never reads it

    Caller->>Registry: validate_settings("postgres", component.settings)
    Registry->>Plugin: resolve by technology id
    Plugin-->>Registry: schema + rules
    Registry-->>Caller: (SettingsIssue, ...) - empty when acceptable
```

The core depends on `SettingsSchemaResolver`, not on the registry, and never on the plugin.
Dependencies point inward.

## The full pipeline, and what M1 covers

```mermaid
flowchart LR
    UI[Wizard / Canvas] --> M
    M[Canonical Project Model]
    M --> V[Validation M3]
    V --> R[Recommendation M4]
    R --> M
    M --> A[Artifact Generator M5]
    A --> D[Deployment M9]
    M <--> F[(dps.project.yaml)]

    style M fill:#2d6a4f,color:#fff
    style F fill:#40916c,color:#fff
```

M1 delivers the two filled boxes - the model and its file format - plus the ports the rest will
implement. Everything else is a consumer.
