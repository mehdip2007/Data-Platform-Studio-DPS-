# Backend - Known Limitations

What the store deliberately does not do, and what it cannot do yet. The two need different
responses, so they are separated.

## By design

### Delete is permanent

`delete(name)` removes the project and every version of it. There is no soft delete, no
`deleted_at`, no trash. The CLI's `--yes` is the only guard, and it exists precisely because the
operation is unrecoverable.

Deferred rather than dismissed: an audit trail is a real requirement the moment DPS runs somewhere
other than one developer's laptop, and it is a column and a filter, not a redesign.

### No cross-project queries

"Which projects use Kafka?" cannot be answered without loading every project and looking. The
document store made that trade knowingly: JSONB keeps it *possible* - a GIN index, or a
denormalized side table populated on save - without decomposing the model into tables today, for a
use case that does not exist yet.

### Single user, no ownership

There is no owner, no tenant, no permission. Anyone who can reach the database can read, write and
delete anything in it. M6 is single-user; multi-tenancy is tied to an authentication layer that
does not exist.

### One database, PostgreSQL

The column types are portable so the contract can run against SQLite in tests, and that is the
whole reason. The migration targets PostgreSQL, `gen_random_uuid()` assumes PostgreSQL 13+, and
JSONB is the point of the storage decision. Do not read the portable types as support for running
on SQLite in production.

### `create_schema` is not a migration

It runs `create_all` and does **not** stamp an Alembic revision, so a database built with it is not
one Alembic can subsequently migrate. That is deliberate and stated where the function is defined -
a convenience that silently produced an unmigratable database would be worse than the
inconvenience it saved.

### The repository does not validate

`save` stores whatever `Project` it is given. A project with validation errors can be saved.

That is the same posture `dps generate` takes from the other direction: generation is gated on
validation because broken output is worse than no output, but *storage* of work in progress is
legitimate. An architecture mid-design is exactly what someone wants to save and come back to.

## Current limits

### Concurrent saves serialise, they do not merge

Two clients that load version 3 and both save produce versions 4 and 5. Neither is lost - which is
the point of append-only - but nothing detects that they were edits of the same parent, and
version 5 does not contain version 4's change.

Passing `expected_version_number` turns the save into a compare-and-swap: the second author is
refused with a `VersionConflictError` naming the version to load, instead of silently reverting the
first. The comparison happens inside the same row lock that serialises the numbering, so it cannot
pass and then stop being true before the insert. Without the argument, saves append
unconditionally, exactly as before. See ADR-0016.

What is still true: nothing *merges*. A conflict tells you to load the newer version and reapply.

### The version-string lookup can still surprise

`load(name, "0.1.0")` returns the newest version carrying that string. If an author saved three
times without bumping it, the two older ones are reachable only by `version_number`. That is the
documented rule rather than a bug, but it is a rule a user has to know.

`dps projects versions NAME` shows both numbers side by side for exactly this reason.

### No pagination

`list_projects` and `list_versions` return everything. Fine for a laptop and a few hundred
versions; not fine for a busy multi-user server, which is a problem to solve when there is one.

### Nothing prunes history

Every save is kept forever. A project saved by an autosaving UI every thirty seconds would
accumulate rows without limit. No retention policy exists, and the Canvas (M8) is exactly the
client that would create the problem.

### Integration tests need a database

The PostgreSQL-specific assertions - JSONB storage, `SELECT ... FOR UPDATE` under real concurrency,
and migration/ORM agreement - skip without `$DPS_DATABASE_URL`. CI provides one. On a laptop
without it they simply do not run, so a change that breaks only PostgreSQL passes locally and
fails in CI.

The repository contract itself runs in-process against SQLite, so this is a narrow gap rather than
the whole package being unverified.

## Not defects

- **No HTTP API.** The next increment of M6.
- **No frontend.** M7 and M8.
- **`ProjectRepository` is the core's only async port.** The other five are synchronous queries
  and have no reason to change.
