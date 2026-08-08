# Handoff

A snapshot of where Data Platform Studio stands, for whoever (human or agent) picks this up next.
See `AGENT.md` for the durable project constitution; this file is the fast-moving complement to it.

## Current progress

Milestones **M1-M4 are complete and merged to `main`** (PRs #1-#3). Five distributions live in one
uv workspace under the `dps` namespace package: `dps-core`, `dps-plugin-sdk`, `dps-validation`,
`dps-recommendation`, `dps-cli`. `make check` passes clean: `ruff format --check`, `ruff check`,
`mypy --strict`, and 592 tests with branch coverage enforced per package.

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

## Completed subtasks (this session)

- Fixed the M4 recommendation-engine test suite: false-rejection bug caused by tests using the
  no-op `PermissiveTechnologyCatalog` instead of a scoped `FakeCatalog`, plus assorted mypy-strict
  fallout (Protocol attribute narrowing, imports moved to module scope).
- Added `tests/unit/cli/test_recommend.py` (11 tests) to close a coverage gap on `dps.cli`
  (74% -> 95%).
- Updated `README.md`, `ROADMAP.md`, `CHANGELOG.md`, `AGENT.md` for M4 completion, with a
  CLI-verified `dps recommend` example in the README rather than a fabricated one.
- Opened, and the user merged, PR #3 (`m4-recommendation` -> `main`).
- Synced local `main` to `origin/main` post-merge.
- Added `AGENTS.md`, `PRODUCT.md`, `ADR-abstraction.md` to version control at the user's request.

## Next steps

**M5 - Artifact Generator** is next per `ROADMAP.md`: Jinja2 templates turning a validated
`Project` into real deployment artifacts — Docker Compose, Helm values, Terraform, dbt profiles,
Airflow DAGs, diagrams and docs. It depends on M4 only loosely: a sane default is to generate from
a project with no outstanding errors, but recommendation is not a hard gate since a user can fix
issues by hand.

M5 has not started. Per `CLAUDE.md`'s documentation-first rule and the ADR requirement for
architecture changes, it needs a design pass before implementation — at minimum this has to settle:

- **New distribution or new module?** Likely a new `dps-generation` (or `dps-artifacts`) workspace
  package, mirroring the `dps-validation` / `dps-recommendation` shape, plus `templates/` (M5 in
  the repository layout table) for the actual Jinja2 templates.
- **Where a generator's output settings/config live** — analogous to how `Component.settings` is
  opaque to `core/` and owned by the plugin (ADR-0003); each plugin will need to say what it
  contributes to which artifact kind.
- **How multiple artifact kinds compose** (e.g. a project that wants both Docker Compose and
  Terraform) and what the CLI surface looks like (`dps generate`?).
- Whether this is ADR-worthy on its own or fits inside the existing plugin-manifest shape.

## Open bugs

None known. `make check` is clean on `main` as of commit `068c320`.

## Housekeeping notes

- Untracked-but-intentionally-not-added: `AGENT copy.md` (a stray duplicate, ignored by design —
  see `AGENTS.md`'s gotchas section), `claude_code_zai_env.sh`, and tool-config directories
  (`.claude/`, `.serena/`, `.zcode/`, `.github/agents|hooks|skills/`). None of these were requested
  for version control; leave them untracked unless separately asked.
- Local/remote feature branches `m3-validation` and `m4-recommendation` still exist post-merge and
  have not been deleted (not requested).
