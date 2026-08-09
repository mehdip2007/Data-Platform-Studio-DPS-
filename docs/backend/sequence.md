# Backend - Sequence

## `dps projects save dps.project.yaml`

```
CLI                    codec            repository              database
 │                       │                   │                     │
 │ load_project(path) ──>│                   │                     │
 │<── Project ───────────│                   │                     │
 │                       │                   │                     │
 │ asyncio.run(save(project)) ──────────────>│                     │
 │                       │                   │ BEGIN               │
 │                       │                   │ SELECT project      │
 │                       │                   │   WHERE name=?      │
 │                       │                   │   FOR UPDATE ──────>│
 │                       │                   │<── row or None ─────│
 │                       │                   │                     │
 │                       │                   │ (if None) INSERT project
 │                       │                   │                     │
 │                       │                   │ SELECT MAX(version_number) ─>
 │                       │                   │<── 2 ───────────────│
 │                       │<─ project_to_document(project)          │
 │                       │                   │ INSERT version 3 ──>│
 │                       │                   │ COMMIT              │
 │<── ProjectVersionInfo ────────────────────│                     │
 │                                                                 │
 │ print "saved 'analytics' as version 3 (0.2.0)"
```

Four things worth noticing.

**The row lock comes first.** It is held for the whole transaction, so a concurrent save of the
same project waits rather than reading the same `MAX` and racing. Two saves of *different*
projects never contend - the lock is on one project's row.

**The document is the codec's, unchanged.** `project_to_document` is the same function that writes
a YAML file. Nothing here knows the shape of a component.

**No `RETURNING`, no refresh.** `created_at` is generated in Python, so every field of the returned
`ProjectVersionInfo` is known before the commit. There is no second round trip to read back what
the application already had.

**The project row is created lazily.** A project exists because something was saved under its name;
there is no separate "create project" step to forget.

## `dps projects load analytics --version 0.1.0`

```
CLI                      repository                    database
 │ asyncio.run(load("analytics", "0.1.0")) ─>│              │
 │                            │ SELECT id FROM projects ───>│
 │                            │<── id or None ──────────────│
 │                            │
 │                            │  (None → ProjectNotFoundError, naming the version)
 │                            │
 │                            │ SELECT * FROM project_versions
 │                            │   WHERE project_id=? AND user_version=?
 │                            │   ORDER BY version_number DESC LIMIT 1 ──>
 │                            │<── row or None ─────────────│
 │                            │
 │                            │  (None → ProjectNotFoundError, naming the version)
 │                            │
 │                            │ project_from_document(row.document)
 │<── Project ────────────────│
 │
 │ dump_project(project) → stdout, or -o FILE
```

The `ORDER BY ... DESC LIMIT 1` is the whole of the newest-match rule. `load_version` replaces the
`user_version` predicate with `version_number = ?` and drops the ordering, because that address
matches at most one row by constraint.

Two lookups rather than one join: the first distinguishes "no such project" from "no such version",
which is the difference between two error messages a user can act on and one that says less than
it knows.

**Loading goes through the codec's migration machinery.** A document stored under schema version 1
and loaded after a schema version 2 migration is upgraded on the way out, exactly as a file would
be (ADR-0004). The database stores documents; it does not store `Project` objects, so it never
holds a shape the current code cannot read.

## `dps projects list`

One query, not one per project:

```sql
SELECT p.name, v.user_version, newest.total, v.created_at
  FROM projects p
  JOIN (SELECT project_id,
               MAX(version_number) AS highest,
               COUNT(id)           AS total
          FROM project_versions
         GROUP BY project_id) newest ON newest.project_id = p.id
  JOIN project_versions v ON v.project_id = p.id
                         AND v.version_number = newest.highest
 ORDER BY p.name
```

A listing that issues N+1 round trips is the standard way this endpoint becomes the slow one, and
it is much cheaper to avoid now than to diagnose later.

## `dps projects delete analytics --yes`

```
CLI ── asyncio.run(delete("analytics")) ──> repository
                                              │ SELECT project WHERE name=?
                                              │ (None → ProjectNotFoundError)
                                              │ session.delete(row)
                                              │   → ORM cascade deletes every version
                                              │ COMMIT
```

Deleted through the ORM so the cascade behaves identically on SQLite and PostgreSQL. Without
`--yes` the CLI never reaches the repository at all.

## Rollback

There is no rollback operation, because it does not need one:

```
load_version("analytics", 1)  ──>  Project
save(project)                 ──>  version 4
```

Version 1 is still there. So are 2 and 3. Reverting is an append, which is what append-only
storage buys - and the reason `load_version` exists, since the author's version string can name
three versions and the counter names exactly one.
