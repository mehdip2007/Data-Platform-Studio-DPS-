# Backend - Architecture

## The shape

```
dps-cli  ──asyncio.run──┐
                        ├──> ProjectRepository (Protocol, in dps-core)
future FastAPI ─────────┘             ▲
                                      │ implements
                     ┌────────────────┴────────────────┐
                     │                                 │
       InMemoryProjectRepository            SqlAlchemyProjectRepository
            (dps-core)                            (dps-backend)
         dict of documents                    PostgreSQL, JSONB documents
```

Dependencies point inward. `dps-backend` depends on `dps-core`; nothing depends on
`dps-backend` except the CLI's wiring and, later, the API. Removing PostgreSQL from the project
would mean deleting one package and changing no other.

## Modules

| File | Responsibility |
|---|---|
| `tables.py` | The two tables. Declarative mappings only - no queries. |
| `database.py` | Engine, session factory, schema creation, and where the URL comes from. |
| `repository.py` | `SqlAlchemyProjectRepository`: the port, in SQL. |
| `migrations/` | Alembic. The schema of record in deployment. |

`tables` rather than `models`, deliberately: in DPS "the model" is the Canonical Project Model, and
these are not it. They are the storage of one. ADR-0012 rejects SQLModel for conflating those two
things; reusing its vocabulary would reintroduce the conflation by the back door.

## Why a document store

The alternative was a components table, a connections table, an environments table - a relational
decomposition of the model.

That needs a mapping layer between an immutable, deeply nested, plugin-extensible model and a
mutable flat schema, and that mapping is a *second representation of the same fact*. ADR-0003
rejects exactly this: two representations of one fact is how they diverge. The codec's round-trip
property test already guarantees the document is lossless; a second mapping would need its own
equivalent guarantee, maintained forever.

So the column holds `project_to_document(project)`, unchanged, and loading is
`project_from_document(row.document)`. One representation, already tested.

JSONB rather than text keeps the door open: a future "which projects use Kafka?" is a GIN index or
a denormalized side table, not a migration of every stored project.

## Why the column types are dialect-portable

`Uuid` rather than `postgresql.UUID`; `JSON().with_variant(JSONB(), "postgresql")` rather than
`JSONB`; a client-side `_now()` rather than `server_default=now()`.

This is a **testing** decision, not a promise of multi-database support. PostgreSQL is the
production target and the only one the migration targets. But portable types mean the repository
contract can run in-process against SQLite - the same repository class, the same SQL - so the query
code is genuinely covered on a machine with no database service, and the integration suite narrows
to the assertions that truly require PostgreSQL.

The timestamp choice has a second reason that points the same way: SQLite returns naive datetimes,
so a `created_at` whose tz-awareness depends on the dialect is a trap for anyone comparing two of
them. Generating it in Python also removes a round trip - a server default is only readable after
asking the database for a value the application could have produced itself.

## Why async, everywhere

FastAPI is async, and a blocking database call inside an async endpoint is a well-known way to
stall an event loop. The persistence layer is async from the start so the API does not arrive with
a rewrite attached.

The cost is one `asyncio.run` in the CLI, at its outermost boundary. That is the whole bridge.

This makes `ProjectRepository` the core's first async port. The other five are synchronous
queries; this is the only one whose caller needs an event loop.

## How a version number is allocated

`save` locks the project row (`SELECT ... FOR UPDATE`) for the length of the transaction, reads
`MAX(version_number)`, and inserts the next one.

Without the lock, two concurrent saves read the same maximum and race. The unique constraint would
catch it - but as an integrity error, which is not the next version either caller asked for. The
lock turns a would-be failure into two successive versions.

The constraint stays regardless. A lock enforces the invariant while the code is right; the
constraint enforces it when the code is wrong.

## Deletion

`delete` removes the project through the ORM, not with a bulk `DELETE`.

The foreign key declares `ON DELETE CASCADE`, but SQLite does not enforce foreign keys unless
asked, so a bulk delete would orphan version rows there and not on PostgreSQL. A difference
between the test dialect and the production one is how a suite stops meaning anything - so the
cascade runs at the ORM level, where both dialects behave alike, and the database constraint stays
as the backstop for anything deleting rows directly.

## Migrations

Alembic owns the schema in deployment. `create_schema()` exists for tests and a first local run,
and deliberately does not stamp a revision - a database built with it is not one Alembic can then
migrate, and pretending otherwise would be worse than the inconvenience.

`env.py` reads `$DPS_DATABASE_URL`, the same variable the application reads. One place a database
is configured, so a migration cannot quietly run against a different one than the code talks to.

The integration suite runs `compare_metadata` against a migrated database, so a table changed in
`tables.py` without a migration fails CI. The same discipline as the committed JSON Schema:
generated, and checked.
