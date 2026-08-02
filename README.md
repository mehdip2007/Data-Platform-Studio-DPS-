# Data Platform Studio (DPS)

Open-source platform for designing, validating, generating and deploying data platforms.

DPS is a **platform composer**. You design a data architecture - storage, streaming, processing,
transformation, scheduling, warehousing, visualization, monitoring - and DPS generates the
production-ready project from it: Docker Compose, Helm values, Terraform, dbt profiles, Airflow
DAGs, diagrams and documentation.

Everything is derived from one Canonical Project Model. Nothing bypasses it.

> **Status: early.** Milestone M1 is complete: the Canonical Project Model and its file format
> exist, are tested, and are documented. There is no UI, no API and no generator yet. See
> [ROADMAP.md](ROADMAP.md).

## Quickstart

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer.

```bash
uv sync
```

```python
from dps.core.model import Component, Connection, ConnectionRole, Project, StackCategory
from dps.core.serialization import dump_project, save_project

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

print(project.graph.topological_order())  # ('minio', 'spark') - startup order
save_project(project, "dps.project.yaml")
print(dump_project(project))
```

A larger, realistic architecture is committed at
[`docs/examples/minimal-lakehouse.yaml`](docs/examples/minimal-lakehouse.yaml).

## Development

```bash
make check
```

That runs exactly what CI runs: format check, lint, strict type check, tests with coverage, and a
check that the committed JSON Schema still matches the model.

| Command | What it does |
|---|---|
| `make install` | `uv sync` - create the virtualenv and install every workspace package |
| `make format` | Rewrite code to the canonical format (`ruff format`, `ruff check --fix`) |
| `make lint` | `ruff format --check` and `ruff check` |
| `make typecheck` | `mypy` in strict mode |
| `make test` | `pytest` with branch coverage (90% floor on `dps.core`) |
| `make schema` | Regenerate `docs/reference/project-model.schema.json` |
| `make check` | All of the above |

Run a single test:

```bash
uv run pytest tests/unit/core/test_project.py::TestDerivations::test_with_component_revalidates
```

Run one file, or one class:

```bash
uv run pytest tests/unit/core/test_graph.py -v
```

Optionally, install the pre-commit hooks so the same gate runs before each commit:

```bash
uv run pre-commit install
```

## Repository layout

```
core/          dps-core: the Canonical Project Model and the ports outer layers implement
backend/       FastAPI service                                          (M6)
frontend/      Next.js Wizard and Canvas                                (M7, M8)
plugins/       one isolated plugin per supported technology             (M2)
templates/     Jinja2 templates for generated artifacts                 (M5)
deployments/   deployment assets                                        (M9)
tests/         unit, property and integration suites
scripts/       developer and CI utilities
docs/          architecture, ADRs, module docs, examples, reference
```

Dependencies point inward: `core/` never imports from `backend/`, `frontend/` or `plugins/`.

## Documentation

| | |
|---|---|
| [AGENT.md](AGENT.md) | The project's constitution and current state |
| [ROADMAP.md](ROADMAP.md) | Milestones M0-M11 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute |
| [Architecture](docs/architecture/) | System architecture and design notes |
| [ADRs](docs/architecture/ADR/README.md) | Every architectural decision, and why |
| [Project Model](docs/project-model/overview.md) | The module that everything else reads from |

## License

Apache 2.0. See [LICENSE](LICENSE).
