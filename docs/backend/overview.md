# Backend - Overview

Until M6 a DPS project lived in one place: a YAML file on disk. That is enough for a CLI and not
enough for a server, which serves many projects, must survive a restart, and will one day be asked
by a Canvas to load and save without a filesystem to point at.

`dps-backend` is that store. It is **a document store, not a database schema for the model**: each
saved version is the same canonical JSON document the codec already writes to a file, held in one
JSONB column. There is no components table and no connections table.

```bash
export DPS_DATABASE_URL=postgresql+asyncpg://localhost/dps
uv run alembic -c dps-backend/alembic.ini upgrade head
```

```bash
uv run dps projects save docs/examples/minimal-lakehouse.yaml
```

```
saved 'minimal-lakehouse' as version 1 (1.0.0)
```

```bash
uv run dps projects versions minimal-lakehouse
```

```
minimal-lakehouse
    2  1.0.0  2026-08-08T15:48:35Z
    1  1.0.0  2026-08-08T15:48:35Z
```

Both versions say `1.0.0`, because that is the version in the project file and nothing requires
changing it between saves. The left column is what tells them apart.

## Two numbers, and they are not the same

This is the one thing to understand before using any of it.

| | what it is | unique? |
|---|---|---|
| `user_version` | the author's own `Project.version`, e.g. `"0.1.0"` | **no** |
| `version_number` | the repository's counter, 1-based, one per save | **yes** |

Nothing requires an author to change their version string between saves, so three versions may all
say `0.1.0`. That is why there are two ways to load one:

```python
await repository.load("analytics")  # the newest
await repository.load("analytics", "0.1.0")  # the newest one carrying that string
await repository.load_version("analytics", 1)  # exactly that one
```

`load_version` is not a convenience. Rollback is *load version N and save it as the newest*, and
that is unimplementable with an address that can mean three things.

## Append-only

Every save inserts. Nothing updates a stored version, and the only delete removes a whole project.

This is the immutable model (ADR-0003) carried into storage: editing a project derives a new one,
so storing an edit appends a new version. Rollback becomes an append rather than a destructive
operation, and two clients saving concurrently cannot silently overwrite each other.

## In Python

```python
from dps.backend import SqlAlchemyProjectRepository, create_engine
from dps.core.serialization import load_project

engine = create_engine("postgresql+asyncpg://localhost/dps")
repository = SqlAlchemyProjectRepository(engine)

await repository.save(load_project("dps.project.yaml"))
await repository.list_projects()
await repository.list_versions("analytics")
```

Every method is `async`. The CLI bridges to synchronous with `asyncio.run` at its outermost
boundary; the FastAPI server that comes next is async natively.

## Where the abstraction lives

`ProjectRepository` is a Protocol in **`dps.core.ports.projects`** - declared by the consumer,
implemented by the provider, exactly as the four ports before it. The core never imports
SQLAlchemy and its test suite needs no database.

The core also ships `InMemoryProjectRepository`, the default and the test double. It stores
canonical documents and reloads them through the codec, so it is not a simplified model of
persistence - it *is* persistence, without a database behind it.

## What it checks itself against

One behavioural contract in `tests/contract/project_repository.py` runs against **every**
implementation: the in-memory repository, and the SQLAlchemy one. The SQLAlchemy repository runs
that contract in-process against SQLite, so the real query code is covered without a database
service; the PostgreSQL-only facts - JSONB storage, `SELECT ... FOR UPDATE` under concurrency, and
that the Alembic migration produces the schema the ORM declares - are asserted in the integration
suite against a real server.

## Where to go next

- [architecture.md](architecture.md) - how it is put together and why
- [api.md](api.md) - the port, the repository, the CLI
- [sequence.md](sequence.md) - what happens during a save and a load
- [limitations.md](limitations.md) - what it deliberately does not do
- [future-work.md](future-work.md) - the HTTP API, and what comes after
- [ADR-0012](../architecture/ADR/ADR-0012-project-persistence.md) - the decisions behind all of it
