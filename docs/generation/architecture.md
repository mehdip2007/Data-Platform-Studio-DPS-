# Artifact Generator - Architecture

## Position in the system

The generator is the first subsystem whose output is a file a user executes, not a report a user
reads. It sits after validation (which gates it) and before deployment (M9, which will consume its
output):

    dps-core (model + ports)
        ↑
    dps-validation (gates generation)
        ↑
    dps-recommendation (optional, fixes issues first)
        ↑
    dps-generation (renders artifacts)
        ↑
    dps-cli (composition root: wires Registry into all of the above)

The generator reaches the plugin world through one port:

| Port | Question it answers |
|---|---|
| `TemplateProvider` | "What is the rendered-source text for this technology's `docker-compose` template?" |

The `Registry` implements it structurally, the same way it implements `SettingsSchemaResolver`,
`TechnologyCatalog`, and `ComponentRuleProvider`. The generator never imports the SDK.

## Module layout

    dps-generation/src/dps/generation/
    ├── __init__.py        Re-exports Generator, GenerationReport, GenerationProblem
    ├── engine.py          Generator.generate() - the orchestration loop
    ├── rendering.py       Jinja2 rendering + YAML parsing of a plugin's fragment
    ├── compose.py         Structural-field merging (ports, volumes, environment, deploy, depends_on)
    └── report.py          GenerationReport + GenerationProblem

## What a template is

A template is a Jinja2 file declared in a plugin's manifest under `templates.docker-compose`. It
receives a narrow context - the component's identity and settings - and renders a YAML fragment
containing only technology-specific keys. The engine reads the fragment, merges the model-derived
structural fields into it, and assembles the final service block.

The split between plugin-owned and engine-owned keys is the load-bearing architectural decision.
See [ADR-0011] for the full rationale.

## What the engine owns

The engine merges these keys into every service, silently overwriting anything the template sets
under them:

| Key | Source |
|---|---|
| `ports` | `Component.ports` (host:container/protocol) |
| `volumes` | `Component.volumes` (named, prefixed with component id) |
| `environment` (secret placeholders) | `Component.secrets` (appended to template-provided entries) |
| `deploy.resources` | `Component.resources` (cpu, memory, replicas) |
| `depends_on` | `Project.graph.topological_order()` |

A plugin that sets any of these finds its values replaced. The model is the source of truth; a
template that disagrees with the model on a structural fact is wrong by definition.

## Failure isolation

A component whose template is missing, unreadable, or raises a rendering error is reported as a
`GenerationProblem` and skipped. The remaining components generate normally. Dangling
`depends_on` entries - ones pointing at a skipped service - are dropped from the output, so Docker
Compose never sees a reference to a service that does not exist.

This mirrors the validation engine's posture: one broken plugin is a problem attributed to that
plugin, not a reason to stop the run.

## Determinism

The generator iterates components in `Project.graph.topological_order()`, which is alphabetically
stable (Kahn's algorithm with alphabetical tie-breaking, per ADR-0003). YAML is dumped with
`sort_keys=True`. Two runs over the same project produce byte-identical output.

[ADR-0003]: ../architecture/ADR/ADR-0003-canonical-project-model.md
[ADR-0011]: ../architecture/ADR/ADR-0011-artifact-generation.md
