# Artifact Generator - Overview

The artifact generator turns a validated project into deployment artifacts. M5 renders exactly one
target: a Docker Compose file that is runnable as-is. Everything the model says about a component -
its image, settings, ports, volumes, resources, secrets, and dependencies - is merged into a
single `docker-compose.yml` per project.

```bash
dps generate dps.project.yaml -o ./out
```

    wrote ./out/docker-compose.yml

The generated file for a one-component Postgres project:

    services:
      db:
        deploy:
          resources:
            limits:
              cpus: '0.5'
              memory: 512M
        environment:
        - MAX_CONNECTIONS=200
        - SHARED_BUFFERS_MB=256
        - POSTGRES_PASSWORD=${POSTGRES_PASSWORD}
        image: postgres:16
        ports:
        - 5432:5432/tcp
        volumes:
        - db-pgdata:/var/lib/postgresql/data
    volumes:
      db-pgdata: {}

The `image` and the technology-specific `environment` entries came from the plugin's template. The
`deploy.resources`, the `POSTGRES_PASSWORD` placeholder, the `ports`, and the `volumes` were merged
in by the engine from the project model. The plugin never touched them.

## In Python

```python
from dps.generation import Generator

report = Generator(templates=registry).generate(project)
for path, content in report.artifacts.items():
    print(f"wrote {path}: {len(content)} bytes")
```

The `templates` argument is a `TemplateProvider` - the port the core declares and the plugin
registry implements. In the CLI, the same `Registry` object that supplies validation's catalog and
settings also supplies templates:

```python
from dps.generation import Generator
from dps.plugin_sdk import Registry

registry = Registry()
report = Generator(templates=registry).generate(project)
```

## What it generates

| Target | Output file | Source |

M5 generates exactly one target. The table above has one row because there is one target; Helm,
Terraform, dbt profiles, DAGs, and diagrams are later milestones.

## Four things worth knowing

**The model is the source of truth for structural facts.** Ports, volumes, resource limits,
secret placeholders, and startup ordering all come from the project model. The plugin template
renders only the technology-specific fragment (`image`, `command`, technology-specific
environment). If a template sets a structural key, the engine silently overwrites it. See
[ADR-0011](../architecture/ADR/ADR-0011-artifact-generation.md).

**Generation is gated on validation.** `dps generate` validates first and refuses to produce
output if there are errors. Warnings do not block generation. There is no bypass; the fix for a
project with errors is to fix the project.

**Output is wholesale overwrite.** The `-o DIR` directory is created if absent, and every file in
it is overwritten without inspection. The directory is a generated artifact, not a workspace.

**One bad template does not stop the run.** A component whose template is missing or raises is
reported as a `GenerationProblem` and skipped. The remaining components generate normally. Dangling
`depends_on` entries (pointing at a skipped component) are dropped so Docker Compose does not
reject the file.

## Where to go next

- [Architecture](architecture.md) - the `TemplateProvider` port, the template/engine split, and why
  the generator depends on `dps-core` only.
- [API Reference](api.md) - `Generator`, `GenerationReport`, `GenerationProblem`, and the plugin
  template contract.
- [Sequences](sequence.md) - what happens inside one `dps generate` call, end to end.
- [Known Limitations](limitations.md) - wholesale overwrite, one flat network, Docker Compose only.
- [Future Work](future-work.md) - diff-aware output, per-connection networks, `.env.example`, Helm.
- [ADR-0011](../architecture/ADR/ADR-0011-artifact-generation.md) - the decisions this milestone is
  built on.
- [Validation overview](../validation/overview.md) - the engine that gates generation.
