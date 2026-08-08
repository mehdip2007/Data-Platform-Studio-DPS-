# dps-backend

Persistence for Data Platform Studio: a versioned document store for projects, backed by
PostgreSQL.

Depends on `dps-core` only. It implements `ProjectRepository`, the port the core declares; the core
never imports SQLAlchemy and its test suite needs no database.

Storage is a document store, not a relational decomposition. Each version is the canonical JSON
document the codec already produces, held in a JSONB column, so there is no second mapping between
the model and a schema. Saves are append-only: every save is a new version, and rollback is
loading an old version and saving it as the newest.

```python
from dps.backend import SqlAlchemyProjectRepository, create_engine
from dps.core.serialization import load_project

engine = create_engine("postgresql+asyncpg://localhost/dps")
repository = SqlAlchemyProjectRepository(engine)

await repository.save(load_project("dps.project.yaml"))
await repository.list_versions("analytics")
await repository.load_version("analytics", 1)
```

Schema migrations are Alembic, in [`migrations/`](migrations/):

```bash
uv run alembic -c dps-backend/alembic.ini upgrade head
```

See [docs/backend/](../docs/backend/overview.md) and
[ADR-0012](../docs/architecture/ADR/ADR-0012-project-persistence.md).
