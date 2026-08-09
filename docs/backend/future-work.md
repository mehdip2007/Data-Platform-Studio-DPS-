# Backend - Future Work

Ordered by what unblocks the most. Each entry says what it waits on, because several are cheap to
write and expensive to write early.

## This milestone (M6, second increment)

### The HTTP API

The reason the persistence layer exists. FastAPI over the repository: projects, versions, validate,
recommend, generate.

The repository is already async, so the API is a thin wrapper rather than an adaptation layer. The
work is in the HTTP shape - status codes, error bodies, and what a `ProjectNotFoundError` looks
like as a 404 - not in the data access.

**Waits on:** nothing. It is the next increment.

### `dps projects diff`

Two version numbers, one structured difference. The store now holds every version, so the input
exists for the first time.

This is also where **typed project diffing** - deferred since M1 for want of a consumer - finally
gets one. M4 wanted it for recommendations; version history wants it more concretely.

**Waits on:** the diff representation, which deserves deciding once rather than twice.

## Soon after

### Optimistic concurrency

Two clients loading version 3 and both saving get versions 4 and 5, and nothing notices they were
edits of the same parent. Compare-and-swap on `version_number` turns that into a detectable
conflict.

**Waits on:** the API, because a conflict needs a client to report it to. A CLI user editing a file
is not the case that motivates it.

### Retention

Every save is kept forever. An autosaving Canvas would grow the table without limit.

**Waits on:** M8, which is what creates the problem. The policy question (keep every save, or every
save that changed something?) is better answered with a real usage pattern than guessed at now.

### Soft delete and an audit trail

`delete` is a hard cascade. A `deleted_at` column and a filter is a small change; deciding whether
DPS needs an audit log at all is the larger question, and it arrives with multi-user.

**Waits on:** DPS running somewhere other than a laptop.

## Later

### Cross-project queries

"Which projects use Kafka?", "which use a technology with no plugin installed?" A GIN index on
`document`, or a denormalized index table populated on save. The document store was chosen so this
stays possible without decomposing the model.

**Waits on:** a concrete question someone actually wants answered. Building the index first means
indexing the wrong thing.

### Ownership, tenancy and access control

There is no owner and no permission today. All three arrive together with authentication, and
together they are their own ADR.

**Waits on:** the API and a deployment story.

### Project rename

`name` is the identity, and nothing renames it. A rename is either an UPDATE - which the
append-only rule is otherwise free of - or a copy of the history under a new name. Neither is
obviously right.

**Waits on:** someone wanting it. Recorded so the answer is not improvised into a migration.

### Storing generated artifacts

The store holds projects, not what M5 renders from them. Keeping generated Compose alongside the
version it came from would make "what did we deploy" answerable.

**Waits on:** M9, which is where that question first gets asked.

## Explicitly not planned

- **A relational decomposition of the model.** The document store is the decision ADR-0012 rests
  on; a components table would reintroduce the second representation ADR-0003 rejects.
- **Mutating a stored version.** Append-only is the model's immutability carried into storage.
- **Falling back to a default database URL.** Silently writing to a local database when the
  intended one was not configured is worse than refusing.
- **Production support for SQLite.** Portable column types are a testing decision, not a promise.
