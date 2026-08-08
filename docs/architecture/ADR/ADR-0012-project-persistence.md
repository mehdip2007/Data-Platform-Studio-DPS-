# ADR-0012: Project persistence

## Status

Accepted (2026-08-08, M6).

## Context

Until M5, a DPS project lived on disk as a YAML file, read by `load_project` and written by
`save_project`. That is enough for a CLI tool. M6 introduces a server, and a server needs a
database: it serves multiple projects, it must survive restarts, and the Canvas UI (M8) will need
to load and save projects over HTTP without a filesystem to point at.

Four questions had to be answered before any table was created.

1. **How is a project stored?** The model is immutable, deeply nested, and carries plugin-owned
   settings the core does not interpret. A relational decomposition (components table, connections
   table) would need a mapping layer between the model and the schema, and would have to handle
   the round-trip fidelity the property tests already enforce. Or the database could store what the
   codec already produces: a canonical document.

2. **What does versioning mean?** The ROADMAP says "project versioning." The model is immutable;
   editing derives a new `Project` via `with_*`. If the database contradicts that by overwriting
   the "current" version in place, the persistence layer and the model disagree about what a
   version *is*, and rollback (a stated product goal) becomes a DELETE rather than a pointer
   change.

3. **Where does the abstraction live, and what may it import?** Validation, recommendation, and
   generation all consume the model through ports the core declares. Persistence is the same
   pattern: the core declares what it needs (save, load, list, delete), and the database
   implementation lives in an outer package. If the implementation is in core, the core gains a
   SQLAlchemy dependency and the test suite needs a database; if there is no port, the CLI and the
   future API each reach into the database by hand.

4. **Synchronous or asynchronous?** FastAPI is async, and a blocking database call inside an async
   endpoint is a well-known performance trap. The persistence layer either is async from the start
   or is rewritten when the API lands.

## Decision

### 1. The database is a document store, not a relational decomposition

Each project version is stored as the canonical JSON document that `project_to_document` already
produces - the same document the YAML codec serializes, stored as a JSONB column. There is no
components table, no connections table. The database is an indexed document store over the
canonical format (ADR-0004).

This is deliberate. The canonical document *is* the project; the codec's property tests already
guarantee round-trip fidelity; storing anything else means maintaining a second mapping between the
model and a relational schema, which is exactly the kind of parallel representation ADR-0003
rejects ("two representations of one fact is how they diverge"). The JSONB column preserves
queryability for future cross-project features without requiring decomposition today.

### 2. Versioning is append-only; every save creates a new version

The `project_versions` table is append-only. `save` always inserts a new row with a monotonically
increasing `version_number` per project. There is no UPDATE of an existing version and no DELETE
of a version (except `delete(name)`, which removes the entire project and all its versions).

This matches the immutable-model philosophy (ADR-0003: editing derives a new `Project`) and the
Git-native stance (ADR-0004: a project file is meant to be committed). Rollback is natural -
"revert to version N" is "load version N and save it as N+1" - and concurrent edits never
overwrite each other silently.

The user-facing version (`Project.version`, e.g. `"0.1.0"`) is carried alongside the monotonic
`version_number` as `user_version`. The two are distinct: the user controls the string; the
database controls the integer.

### 3. A `ProjectRepository` port in core, implemented by `dps-backend`

The core declares `ProjectRepository` - a `typing.Protocol` in `dps.core.ports.projects` - with
six methods: `save`, `load`, `load_version`, `list_versions`, `list_projects`, `delete`. The
`dps-backend` package provides `SqlAlchemyProjectRepository`, the real implementation. An
`InMemoryProjectRepository` ships in core as the default and the test double, mirroring the
`Permissive*` defaults the other ports carry.

**Why there are two loads.** Decision 2 makes `user_version` deliberately non-unique: the author
controls the string, and nothing requires them to bump it between saves. A single
`load(name, version)` therefore cannot be both the convenient address and the exact one. The two
are split:

- `load(name, version)` takes the author's string and resolves an ambiguous match to the **newest**
  version carrying it, which is what someone typing a version they recognise means.
- `load_version(name, version_number)` takes the repository's counter, which is unique by
  construction.

The exact form is not a convenience. This decision's own rollback story - "revert to version N is
load version N and save it as N+1" - is unimplementable without an address that means exactly one
version, which the author's string does not.

This follows the pattern the four existing ports (settings, catalog, component rules, templates)
already established. The core never imports SQLAlchemy; the test suite for core needs no database;
the CLI and the future API consume the port.

### 4. Async from the start

Every method on `ProjectRepository` is `async`. The SQLAlchemy implementation uses the async
engine (`create_async_engine`) with the `asyncpg` driver. The CLI bridges async to sync via
`asyncio.run` at its outermost boundary, which is a one-liner per command and avoids a rewrite
when the FastAPI server lands in the next increment.

## Database schema

Two tables:

    projects
      id          UUID PK DEFAULT gen_random_uuid()
      name        TEXT UNIQUE NOT NULL    (the Project.name slug)
      created_at  TIMESTAMPTZ NOT NULL DEFAULT now()

    project_versions
      id              UUID PK DEFAULT gen_random_uuid()
      project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE
      version_number  INTEGER NOT NULL       (monotonic per project, 1-based)
      user_version    TEXT NOT NULL          (Project.version, e.g. "0.1.0")
      schema_version  INTEGER NOT NULL       (document format version)
      document        JSONB NOT NULL         (canonical project_to_document output)
      created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
      UNIQUE (project_id, version_number)

The `document` JSONB column holds exactly what `project_to_document(project)` returns. Loading is
`project_from_document(row.document)`. The codec's round-trip property test is the guarantee that
this never loses data.

## Alternatives considered

**Relational decomposition** (a table per model entity: components, connections, environments).
Enables SQL queries across projects ("all projects using Kafka"). Rejected: it requires a mapping
layer between the immutable model and a mutable schema, breaks the single-representation guarantee,
and the cross-project query use case does not exist yet. JSONB preserves queryability without the
mapping cost. If a concrete cross-project query need arrives, a denormalized index table is added
without changing the document store.

**Mutable "current version" with archived history.** Simpler reads ("get the project" is one
row). Rejected: it contradicts the immutable-model philosophy, complicates concurrent edits (last-
write-wins silently overwrites), and makes rollback a destructive operation rather than a
pointer change.

**The repository inside core, with a SQLAlchemy dependency.** Maximally convenient - no port, no
indirection. Rejected: it forces every consumer of `dps-core` to install SQLAlchemy and run a
database to test against it, which is the exact cost the other ports exist to avoid. It also makes
the core the place where a database schema lives, violating the dependency rule (ADR-0001).

**SQLModel instead of SQLAlchemy 2.0.** Simpler API, Pydantic-native, from the FastAPI author.
Rejected: it is a younger library with less mature typing under mypy strict, and it conflates the
Pydantic model (the domain) with the ORM model (the persistence), which is the conflation this
ADR's document-store decision exists to avoid.

**Raw asyncpg, no ORM.** Maximum control, minimum dependencies. Rejected: SQLAlchemy 2.0's typed
async API gives the same performance profile with a migration tool (Alembic) and a query builder
that make the schema and the SQL reviewable. Hand-writing SQL and migrations for a two-table
schema is not enough of a win to justify the maintenance surface.

**Synchronous repository.** Simpler today (no `asyncio.run` bridge in the CLI). Rejected: FastAPI
is async, and a blocking database call inside an async endpoint is a performance trap that is
expensive to discover late. The async-to-sync bridge in the CLI is a few lines; rewriting the
repository for async later is not.

## Consequences

- `dps-core` gains one port (`ProjectRepository`), two value types (`ProjectVersionInfo`,
  `ProjectInfo`) and one error (`ProjectNotFoundError`, in `dps.core.errors` with every other core
  error). All additive; no existing project file or test changes.
- The core gains its first `async` public surface. Every other port is a synchronous query, so
  `ProjectRepository` is the one place a consumer needs an event loop - `asyncio.run` in the CLI,
  natively in the future API. The test suite gains `pytest-asyncio` in strict mode, so an async
  test has to say so.
- `dps-backend` is a new package with direct dependencies on `sqlalchemy>=2.0`, `alembic`, and
  `asyncpg`. These are first-time DPS dependencies; none leak into `dps-core`.
- The `InMemoryProjectRepository` in core makes the port testable without a database. The
  SQLAlchemy repository's tests need a PostgreSQL instance; they are marked `@pytest.mark.integration`
  and skipped when no database is configured, so `make check` on a clean machine still passes.
- Loading a project from the database goes through the same `project_from_document` as loading
  from a YAML file, so the codec's migration machinery (ADR-0004) applies equally. A project
  saved under schema version 1 and loaded after a schema version 2 migration is upgraded on load.
- The `version_number` is monotonic per project, not globally. Two projects can each have a
  version 1 without collision.
- `delete(name)` is destructive (cascades to all versions). There is no soft-delete in M6; that is
  a future consideration if undo support is needed.

## Future considerations

- **HTTP API (FastAPI).** The next increment exposes the repository over HTTP. The async
  repository is ready for it; the API is a thin async wrapper around the port.
- **Cross-project queries.** If a concrete need arrives ("which projects use Kafka?"), a
  denormalized index table populated on save - or a JSONB GIN index on `document` - answers it
  without changing the document store.
- **Soft delete and audit trail.** `delete` is currently a hard cascade. An audit table or a
  `deleted_at` column is a future consideration if regulatory or operational needs demand it.
- **Concurrent-edit detection.** Two clients loading the same project and saving different
  versions both succeed (each creates a new version). Optimistic concurrency control (compare-
  and-swap on `version_number`) is a future consideration for the API layer.
- **Project ownership and sharing.** M6 is single-user. Multi-tenancy, ownership, and access
  control are future considerations tied to the authentication layer.
