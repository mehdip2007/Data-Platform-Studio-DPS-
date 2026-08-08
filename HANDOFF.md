# Handoff

A snapshot of where Data Platform Studio stands, for whoever (human or agent) picks this up next.
See `AGENT.md` for the durable project constitution; this file is the fast-moving complement to it.

## Current progress

Milestones **M1-M4 are complete and merged to `main`** (PRs #1-#3). **M5 is complete on the
`worktree-m5-artifact-generator` branch** (not yet merged). Six distributions live in one uv
workspace under the `dps` namespace package: `dps-core`, `dps-plugin-sdk`, `dps-validation`,
`dps-recommendation`, `dps-generation`, `dps-cli`.

- **M1 - Core**: the immutable Canonical Project Model, its YAML/JSON codec, JSON Schema, and
  migrations. `core/` never imports outward (ADR-0001); technologies are opaque plugin ids the
  core does not interpret (ADR-0003).
- **M2 - Plugin SDK**: plugin manifests (`plugin.yaml`), discovery across `--plugin-path`,
  `./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH`, and entry points; the `Registry`; the
  `postgres` reference plugin; `dps plugins list` / `show`.
  See `docs/plugin-sdk/overview.md`.
- **M3 - Validation**: the rule engine, `dps validate`, and the dbt plugin. Every issue explains
  what is wrong and why it matters. Cycles, host-port conflicts and unknown technologies are
  errors; an incomplete architecture is a warning. See `docs/validation/overview.md`,
  ADR-0008, ADR-0009.
- **M4 - Recommendation**: the deterministic `Suggestion` / `RecommendationRule` engine,
  `dps recommend [--accept ID]`, and the `Advisor` port reserved for the M10 AI copilot. Every
  suggestion wraps exactly one `Project.with_*` derivation and is verified by actually applying it
  and re-validating the result before it is offered — a suggestion that introduces a new error is
  rejected, not silently proposed. See `docs/recommendation/overview.md`, ADR-0010.
- **M5 - Artifact Generator**: `dps-generation` renders a validated `Project` into Docker Compose
  via Jinja2 plugin templates. The `TemplateProvider` port is the seam (fourth port the `Registry`
  implements). Plugin templates render only the technology-specific fragment; the engine owns
  `ports`/`volumes`/secrets/`deploy`/`depends_on`. `dps generate [FILE] -o DIR`, gated on
  validation. See `docs/generation/overview.md`, ADR-0011.

## Completed subtasks (this session)

- Completed M5 Tasks 8-12: `dps generate` CLI command (Task 8), CLI tests for `dps generate`
  (Task 9, 11 tests), ADR-0011 (Task 10), `docs/generation/` six-document set (Task 11), and
  ROADMAP/AGENT.md/README/CHANGELOG/HANDOFF updates (Task 12).
- Tasks 1-7 were completed in a prior session on the same worktree branch: the `TemplateProvider`
  port, the `dps-generation` package (engine, rendering, compose-merging, report), the postgres
  reference template, and generation tests.

## Next steps

**M6 - Backend** is in progress on the `m6-backend` branch (off the M5 worktree). The first
increment is the persistence layer: a `ProjectRepository` port in `dps.core.ports.projects`, a
`dps-backend` package with async SQLAlchemy 2.0 + Alembic, and `dps projects` CLI commands. ADR-0012
(document store, append-only versioning, async) is written and Accepted. See
`docs/architecture/ADR/ADR-0012-project-persistence.md`.

The FastAPI HTTP server is the second increment, building on this foundation. The `worktree-m5-
artifact-generator` branch should be pushed and merged (PR #4) before M6 work merges.

## Open bugs

None known. `make check` is clean on the `worktree-m5-artifact-generator` branch.

## Housekeeping notes

- Untracked-but-intentionally-not-added: `AGENT copy.md` (a stray duplicate, ignored by design —
  see `AGENTS.md`'s gotchas section), `claude_code_zai_env.sh`, and tool-config directories
  (`.claude/`, `.serena/`, `.zcode/`, `.github/agents|hooks|skills/`). None of these were requested
  for version control; leave them untracked unless separately asked.
- Local/remote feature branches `m3-validation` and `m4-recommendation` still exist post-merge and
  have not been deleted (not requested).
