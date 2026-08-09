# Handoff

A snapshot of where Data Platform Studio stands, for whoever (human or agent) picks this up next.
See `AGENT.md` for the durable project constitution; this file is the fast-moving complement to it.

## Current progress

Milestones **M1-M4 are complete and merged to `main`** (PRs #1-#3). **M5 is complete and awaiting
merge** in PR #4. **M6's first increment - persistence and versioning - is complete** on the
`m6-backend` branch. Seven distributions live in one uv workspace under the `dps` namespace
package: `dps-core`, `dps-plugin-sdk`, `dps-validation`, `dps-recommendation`, `dps-generation`,
`dps-backend`, `dps-cli`.

- **M1 - Core**: the immutable Canonical Project Model, its YAML/JSON codec, JSON Schema, and
  migrations. `core/` never imports outward (ADR-0001); technologies are opaque plugin ids the
  core does not interpret (ADR-0003).
- **M2 - Plugin SDK**: plugin manifests (`plugin.yaml`), discovery across `--plugin-path`,
  `./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH`, and entry points; the `Registry`; the
  `postgres` reference plugin; `dps plugins list` / `show`.
- **M3 - Validation**: the rule engine, `dps validate`, and the dbt plugin. Every issue explains
  what is wrong and why it matters. See ADR-0008, ADR-0009.
- **M4 - Recommendation**: the deterministic `Suggestion` / `RecommendationRule` engine,
  `dps recommend [--accept ID]`, and the `Advisor` port reserved for the M10 AI copilot. Every
  suggestion is verified by applying it and re-validating before it is offered. See ADR-0010.
- **M5 - Artifact Generator**: `dps-generation` renders a validated `Project` into Docker Compose
  via Jinja2 plugin templates, through the `TemplateProvider` port. Plugin templates render only
  the technology-specific fragment; the engine owns the structural fields. `dps generate`, gated on
  validation. See ADR-0011.
- **M6 increment 1 - Persistence**: `dps-backend`, a versioned **document store**. Each version is
  the canonical JSON document the codec produces, in one JSONB column - no components table, no
  connections table. Append-only, so rollback is "load version N, save it". `ProjectRepository` in
  `dps.core.ports.projects` is the core's first **async** port. `dps projects
  save|list|versions|load|delete`. See ADR-0012 and `docs/backend/overview.md`.

## Completed subtasks (this session)

- Reviewed the merged M5 work and gave PR #4 a real title and body (it had the auto-generated
  "Worktree m5 artifact generator").
- Finished the `ProjectRepository` port that was left as an uncommitted draft: moved
  `ProjectNotFoundError` into `dps.core.errors` with the rest, added `load_version`, and made
  `load` resolve an ambiguous version string to the newest match.
- Built `dps-backend` end to end: tables, engine/session/schema, repository, Alembic migration.
- Wrote one behavioural contract run against both repository implementations, and `dps projects`.
- Wrote `docs/backend/` and updated README / ROADMAP / CHANGELOG / AGENT / HANDOFF.

## Next steps

**M6 increment 2 - the FastAPI HTTP server.** The repository is already async, so the API is a thin
wrapper rather than an adaptation layer; the work is in the HTTP shape - status codes, error
bodies, what `ProjectNotFoundError` looks like as a 404.

Worth settling first: whether the API exposes validate/recommend/generate as endpoints over a
*stored* project, or only as operations on a submitted one. The first makes the server the place
work happens; the second keeps it a store. M7's Wizard is the client that decides.

Optimistic concurrency (compare-and-swap on `version_number`) waits on this increment, because a
conflict needs a client to report it to.

**Merge order:** PR #4 (M5) should land before the M6 branch, which is stacked on it. Once it does,
rebase `m6-backend` onto `main` so the M6 diff is M6 only.

## Two decisions made while implementing, worth knowing about

**ADR-0012 was amended, not superseded.** Implementing it found that its own rollback story -
"revert to version N is load version N and save it as N+1" - is impossible with only
`load(name, version)`, because the author's version string is explicitly non-unique. The port
gained `load_version`, and the ADR gained a "Why there are two loads" section. Editing rather than
superseding was acceptable *only* because ADR-0012 has never been merged or published; a landed
ADR would need a new one.

**Column types are dialect-portable, and that is a testing decision.** `Uuid`,
`JSON().with_variant(JSONB(), "postgresql")`, and a client-side timestamp mean the repository
contract runs in-process against SQLite - the same class, the same SQL - so `dps.backend` reaches
100% coverage with no database service. PostgreSQL remains the only production target. Do not read
the portable types as multi-database support.

## Open bugs

None known. `make check` is clean.

**Unverified:** the PostgreSQL integration tests have never actually executed - no Docker daemon
was available on the machine they were written on. They are statically clean and skip correctly
without `$DPS_DATABASE_URL`. CI now runs a `postgres:16` service, so the next push is their first
real run. The likeliest snag is the `_migrated` fixture, which is synchronous on purpose because
Alembic's `env.py` calls `asyncio.run`.

## Housekeeping notes

- Another session was writing in this worktree concurrently and left a parallel implementation of
  the same milestone (`models.py`, `database.py`). It was merged rather than discarded: its
  portable column types and client-side timestamps won, the async-URL guard and the Alembic
  migration stayed. Worth checking nothing else of that session's work is in flight.
- Untracked-but-intentionally-not-added: `AGENT copy.md`, `claude_code_zai_env.sh`, and tool-config
  directories (`.claude/`, `.serena/`, `.zcode/`, `.github/agents|hooks|skills/`). Leave them
  untracked unless separately asked.
- Local/remote feature branches `m3-validation` and `m4-recommendation` still exist post-merge and
  have not been deleted (not requested).
