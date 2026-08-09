# Artifact Generator - Sequences

## `dps generate`

```mermaid
sequenceDiagram
    participant U as User
    participant C as CLI
    participant V as Validator
    participant G as Generator
    participant T as TemplateProvider
    participant FS as Filesystem

    U->>C: dps generate project.yaml -o ./out
    C->>C: load_project(path)
    C->>V: validate(project)
    V-->>C: ValidationReport
    alt report has errors
        C-->>U: exit 1 (validation errors)
    else clean (warnings OK)
        C->>G: Generator(templates=registry).generate(project)
        loop each component in topological order
            G->>T: template_for(technology, "docker-compose")
            alt template found
                T-->>G: template source
                G->>G: render + merge structural fields
            else no template
                G->>G: record GenerationProblem
            end
        end
        G-->>C: GenerationReport
        C->>FS: write each artifact to ./out/
        C-->>U: exit 0
    end
```

The hard validation gate is the first decision after loading. A project with errors never reaches
the generator; the fix is to fix the project.

## Inside `generate`

```mermaid
sequenceDiagram
    participant G as Generator
    participant R as rendering.py
    participant C as compose.py
    participant E as engine.py

    G->>E: for component in project.graph.topological_order()
    E->>R: render_fragment(template_source, component)
    R-->>E: YAML fragment dict (plugin-owned keys only)
    E->>C: merge_structural_fields(fragment, component, connections_from)
    C-->>E: complete service dict (engine-owned keys merged in)
    E->>E: collect named_volumes for top-level
    E->>E: drop dangling depends_on (targets that were skipped)
    E->>E: assemble {"services": ..., "volumes": ...}
```

The rendering and merging steps are deliberately separate. Rendering produces only the
technology-specific fragment; merging adds the model-derived structural fields. A plugin that
tries to set structural keys in its template finds them overwritten in the merge step.

## Where a missing template goes

```mermaid
flowchart TD
    A[Component in topological order] --> B{template_for returns source?}
    B -- no --> C[Record GenerationProblem]
    C --> D[Skip this component]
    B -- yes --> E[Render fragment]
    E --> F{Render succeeds?}
    F -- no --> G[Record GenerationProblem]
    G --> D
    F -- yes --> H[Merge structural fields]
    H --> I[Add to services dict]
    D --> J{More components?}
    I --> J
    J -- yes --> A
    J -- no --> K[Drop dangling depends_on]
    K --> L{Any services generated?}
    L -- no --> M[Project-level GenerationProblem]
    L -- yes --> N[Assemble docker-compose.yml]
```

A skipped component is never fatal to the run. Its dependents lose their `depends_on` entry (so
Docker Compose does not reject a reference to a missing service), and the run continues. The only
fatal outcome is when *every* component was skipped - then nothing is generated and the report
carries a project-level problem.

## What the user sees

```mermaid
flowchart LR
    A[dps generate] --> B{Validation errors?}
    B -- yes --> C[exit 1: print errors]
    B -- no --> D{Artifacts produced?}
    D -- no --> E[exit 1: print problems]
    D -- yes --> F[Write files to -o DIR]
    F --> G[Print wrote paths]
    G --> H[Print problems to stderr]
    H --> I[exit 0]
```

Exit 0 means at least one artifact was written. Problems (components skipped for missing or broken
templates) go to stderr alongside the success message, never silently.
