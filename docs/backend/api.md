# Backend - API

## The port: `dps.core.ports.projects`

```python
@runtime_checkable
class ProjectRepository(Protocol):
    async def save(self, project: Project) -> ProjectVersionInfo: ...
    async def load(self, name: str, version: str | None = None) -> Project: ...
    async def load_version(self, name: str, version_number: int) -> Project: ...
    async def list_versions(self, name: str) -> tuple[ProjectVersionInfo, ...]: ...
    async def list_projects(self) -> tuple[ProjectInfo, ...]: ...
    async def delete(self, name: str) -> None: ...
```

| Method | Returns | Raises |
|---|---|---|
| `save` | the new version's `ProjectVersionInfo` | - |
| `load` | the newest version, or the newest carrying `version` | `ProjectNotFoundError` |
| `load_version` | exactly that version | `ProjectNotFoundError` |
| `list_versions` | newest first | `ProjectNotFoundError` |
| `list_projects` | ordered by name; `()` when empty | - |
| `delete` | `None` | `ProjectNotFoundError` |

`list_projects` on an empty repository returns `()`, not an error - "nothing stored yet" is an
answer. Every other miss is an error, because the caller named something they expected to exist.

### Value types

```python
@dataclass(frozen=True, slots=True)
class ProjectVersionInfo:
    name: str
    version: str  # the author's Project.version. NOT unique.
    schema_version: int  # document format version
    version_number: int  # the repository's counter. 1-based, unique per project.
    created_at: datetime  # aware, UTC


@dataclass(frozen=True, slots=True)
class ProjectInfo:
    name: str
    latest_version: str
    version_count: int
    last_modified: datetime
```

### The error

`ProjectNotFoundError` lives in `dps.core.errors` with every other core error, and derives from
both `DpsError` and `LookupError`, so ordinary `except LookupError` code works. Its message names
what was actually asked for:

```
No version '9.9.9' of project 'analytics' in this repository. The version string is the
author's own (Project.version), not the repository's counter, so it exists only if some
save carried it.
```

A version asked of an unknown project still reports the version. Widening the miss to "no such
project" would lose what the caller was looking for.

### The default

`InMemoryProjectRepository` ships in the core, mirroring the `Permissive*` defaults the other ports
carry. Not thread-safe, not shared between processes: a default and a test double, not a store to
depend on outliving the process.

## `dps.backend`

```python
from dps.backend import SqlAlchemyProjectRepository, create_engine, create_schema, database_url
```

| Name | What it does |
|---|---|
| `create_engine(url, *, echo=False)` | The async engine. Refuses a URL naming no async driver. |
| `session_factory(engine)` | The session maker the repository consumes. |
| `create_schema(engine)` | `create_all`, for tests and a first local run. **Not** a migration. |
| `database_url()` | `$DPS_DATABASE_URL`, or `None`. |
| `SqlAlchemyProjectRepository(engine)` | The port, over PostgreSQL. |
| `Base`, `ProjectRow`, `ProjectVersionRow`, `DOCUMENT` | The mappings. |

`create_engine` refuses `postgresql://` rather than accepting it and failing later:

```
Database URL 'postgresql://localhost/dps' names no async driver. DPS talks to the database
asynchronously (ADR-0012), so the URL must select an async driver - postgresql+asyncpg://...
rather than postgresql://..., which loads the blocking driver and fails later with an error
that does not explain itself.
```

The repository takes an **engine**, not a URL, and never disposes it. An engine holds a connection
pool; who owns its lifetime is the caller's decision, and building one per request is a standard
way to exhaust a database.

## The CLI: `dps projects`

Every subcommand needs a database. It comes from `$DPS_DATABASE_URL`, or `--database-url`, which
wins when both are set.

| Command | What it does |
|---|---|
| `dps projects save [FILE]` | Read a project file, store it as a new version. |
| `dps projects list` | Every project: versions stored, latest version, when. |
| `dps projects versions NAME` | Every version of one project, newest first. |
| `dps projects load NAME` | Write a stored project as YAML. |
| `dps projects delete NAME --yes` | Remove a project and all its versions. |

```bash
uv run dps projects save docs/examples/minimal-lakehouse.yaml
```

```
saved 'minimal-lakehouse' as version 1 (1.0.0)
```

`save` defaults to `dps.project.yaml`, like every other command that takes a project file.

```bash
uv run dps projects list
```

```
analytics          3 versions   latest 0.3.0  2026-08-08T19:04:11Z
minimal-lakehouse  1 version    latest 1.0.0  2026-08-08T18:55:02Z
```

```bash
uv run dps projects load analytics --version-number 1 -o restored.yaml
```

`load` writes to **stdout** unless `-o` is given, so it composes and cannot clobber a file by
accident. It takes at most one of:

| Flag | Meaning |
|---|---|
| *(none)* | the newest version |
| `--version 0.1.0` | the newest version carrying that author string |
| `--version-number 1` | exactly that version |

Passing both is refused rather than silently preferring one.

Rollback is `load` then `save`, which appends rather than destroys:

```bash
uv run dps projects load analytics --version-number 1 -o /tmp/rollback.yaml
uv run dps projects save /tmp/rollback.yaml
```

`delete` requires `--yes`. There is no soft delete in M6, so the flag is the only thing between a
typo and every version of a project:

```
dps: refusing to delete 'analytics' without --yes. It has 3 versions and there is no
undo: delete removes the project and its entire history.
```

### Exit codes

`0` on success. `1` on a missing file, an unreadable project, no database configured, a project
that does not exist, or a refused delete. Consistent with the rest of the CLI.

### The testing seam

```python
main(argv, registry=None, repository=None)
```

`repository` is injected the same way `registry` already is, so the CLI's tests run against
`InMemoryProjectRepository` and need neither a database nor whatever happens to be installed on
the machine running them.
