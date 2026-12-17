# Data Platform Studio (DPS)

Open-source platform for designing, validating, generating and deploying data platforms.

DPS is a **platform composer**. You design a data architecture - storage, streaming, processing,
transformation, scheduling, warehousing, visualization, monitoring - and DPS generates the
production-ready project from it: Docker Compose, Helm values, Terraform, dbt profiles, Airflow
DAGs, diagrams and documentation.

Everything is derived from one Canonical Project Model. Nothing bypasses it.

> **Status: early.** Milestones M1-M6 are complete: the Canonical Project Model and its file
> format, the Plugin SDK with the `dps` command, the validation engine, the deterministic
> recommendation engine, the Docker Compose artifact generator, and the backend (PostgreSQL
> persistence and a FastAPI HTTP API). M7 (the Wizard UI) is complete; M8 (the Canvas) is in progress. See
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

### Plugins

Every technology DPS supports is a plugin, and a plugin is just a directory with a `plugin.yaml`
manifest - no Python required. The reference plugin is committed at
[`plugins/postgres/`](plugins/postgres/).

```bash
uv run dps plugins list
```

```bash
uv run dps plugins show postgres
```

DPS looks in `--plugin-path`, `./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH`, and the
`dps.plugins` entry points of installed distributions. See
[docs/plugin-sdk/](docs/plugin-sdk/overview.md).

### Validation

```bash
uv run dps validate docs/examples/minimal-lakehouse.yaml
```

```
kafka
  W  deps.streaming-without-consumer
     'kafka' is a streaming component with no consumer, so the events it carries are never
     read and the data goes nowhere
     -> Add a component that reads-from it, or remove it if nothing needs it.
```

Every issue says what is wrong, **why it matters**, and what to do about it. Cycles, host-port
conflicts and unknown technologies are errors; an incomplete architecture produces warnings, not
failures. See [docs/validation/](docs/validation/overview.md).

### Recommendation

```bash
uv run dps recommend docs/examples/minimal-lakehouse.yaml
```

```
recommend.connect-streaming-producer:spark:writes-to:kafka
  Connect 'Stream Processing' to 'Event Bus' (writes-to), addressing 'deps.streaming-without-producer'.
  components: spark, kafka

recommend.known-technology:minio:postgres  (rejected)
  Replace 'minio''s unknown technology 'minio' with 'postgres', installed and in the same storage category.
  -> would introduce: [error] settings.schema minio: Additional properties are not allowed (...)

3 suggestions, 1 rejected
accept one with: dps recommend --accept ID
```

Each suggestion is one `Project.with_*` change, verified by actually applying it and
re-validating the result - the technology swap above is rejected because Postgres does not accept
MinIO's settings, not silently offered anyway. `--accept ID` applies a suggestion and saves the
project; not applying is how you reject one. See [docs/recommendation/](docs/recommendation/overview.md).

### Generation

```bash
uv run dps generate docs/examples/minimal-lakehouse.yaml -o ./out --plugin-path plugins
```

```
dps: [kafka] no template for target 'docker-compose'
dps: [minio] no template for target 'docker-compose'
wrote ./out/docker-compose.yml
dps: [spark] no template for target 'docker-compose'
```

`dps generate` turns a validated project into a Docker Compose file. Only the `postgres` plugin
ships a template today, so in the example above it is the only component that generated a service;
the others are reported as problems and skipped. The output directory is overwritten wholesale;
generation is gated on validation (errors block it, warnings do not). See
[docs/generation/](docs/generation/overview.md).

### Deployment

`dps deploy` runs a project on this machine with Docker Compose. It validates and generates first,
checks every secret the project names has a value, then runs `docker compose up -d
--remove-orphans` in `.dps/deploy/<project>/`:

```bash
export POSTGRES_PASSWORD=change-me
uv run dps deploy my-project.yaml --plugin-path plugins --dry-run   # everything but Docker
uv run dps deploy my-project.yaml --plugin-path plugins
uv run dps status my-project.yaml
uv run dps teardown my-project.yaml             # --volumes also deletes the data
```

Re-deploying after an edit changes only what changed. A missing secret refuses the deploy before
anything starts; DPS writes a `.env.example` listing the keys and never writes or prints a value.
Only the CLI deploys - the API and UIs do not (ADR-0021). `dps serve` answers `GET /healthz` and
`GET /readyz` (ADR-0022). See [docs/deployment/](docs/deployment/overview.md).

### Persistence

A project file is enough for one person. A store is what a server needs, and what keeps history.

```bash
export DPS_DATABASE_URL=postgresql+asyncpg://localhost/dps
uv run alembic -c dps-backend/alembic.ini upgrade head
uv run dps projects save docs/examples/minimal-lakehouse.yaml
```

```
saved 'minimal-lakehouse' as version 1 (1.0.0)
```

Every save appends a version; nothing is overwritten and nothing is updated. Reverting is
therefore an append too - load an old version and save it:

```bash
uv run dps projects load analytics --version-number 1 -o rollback.yaml
uv run dps projects save rollback.yaml
```

Each version is stored as the same canonical document the codec writes to a file, in one JSONB
column - not decomposed into tables. See [docs/backend/](docs/backend/overview.md).

### The Wizard

A guided, browser-based way to build the same project file. Needs Node 22+ and pnpm to build once,
not to run:

```bash
make serve    # builds frontend/dist, then runs dps serve --frontend frontend/dist
```

Open `http://127.0.0.1:8000/`. See [docs/wizard/](docs/wizard/overview.md).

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
| `make test` | `pytest` with branch coverage (90% floor, enforced per package) |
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
core/               dps-core: the Canonical Project Model and the ports outer layers implement
dps-plugin-sdk/     dps-plugin-sdk: plugin manifest, discovery, and registry
dps-validation/     dps-validation: the rules that explain why an architecture is wrong
dps-recommendation/ dps-recommendation: proposed fixes for what validation finds wrong
dps-generation/     dps-generation: renders a validated project into Docker Compose
dps-deployment/     dps-deployment: runs it with Docker Compose (dps deploy / status / teardown)
dps-backend/        dps-backend: the versioned document store for projects
dps-api/            dps-api: the FastAPI HTTP API (validate, recommend, generate, projects)
dps-cli/            dps-cli: the `dps` command
plugins/            one isolated plugin per supported technology (each with its own templates/)
backend/            reserved (empty)                                       (M6 landed in dps-api/)
frontend/           the Wizard UI (Vite + React + TypeScript)              (M7)                
deployments/        reserved (empty)                         (M9 landed in dps-deployment/)
tests/              unit, property and integration suites
scripts/            developer and CI utilities
docs/               architecture, ADRs, module docs, examples, reference
```

Dependencies point inward: `core/` never imports from `backend/`, `frontend/` or `plugins/`. Where
it needs something an outer layer owns, it declares a Protocol in `dps.core.ports` and the outer
layer implements it.

## Documentation

| | |
|---|---|
| [AGENT.md](AGENT.md) | The project's constitution and current state |
| [ROADMAP.md](ROADMAP.md) | Milestones M0-M11 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | How to contribute |
| [Architecture](docs/architecture/) | System architecture and design notes |
| [ADRs](docs/architecture/ADR/README.md) | Every architectural decision, and why |
| [Project Model](docs/project-model/overview.md) | The module that everything else reads from |
| [Plugin SDK](docs/plugin-sdk/overview.md) | Writing, distributing and discovering plugins |
| [Validation](docs/validation/overview.md) | The rules, and how to add one |
| [Recommendation](docs/recommendation/overview.md) | How suggestions are proposed and verified |
| [Generation](docs/generation/overview.md) | How a validated project becomes Docker Compose |
| [Deployment](docs/deployment/overview.md) | `dps deploy`: running it with Docker Compose, from the CLI |
| [Backend](docs/backend/overview.md) | Persistence and project versioning |
| [API](docs/api/overview.md) | The HTTP API the Wizard and Canvas call |
| [Wizard](docs/wizard/overview.md) | The guided UI for designing an architecture |
| [Canvas](docs/canvas/overview.md) | The node-graph view of the same draft (M8) |
| [CLI](docs/cli/overview.md) | The `dps` command |

## License

Apache 2.0. See [LICENSE](LICENSE).
