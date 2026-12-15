# Handoff - DPS M7 increment 3 (finishing the Wizard)

**Branch:** `m7-increment-3`, off `main` at `ac606eb` (PR #8 merged).

Read `AGENT.md` → `HANDOFF.md` first; this does not repeat them.

## Scope

1. Validate on edit (UI only, no ADR).
2. Schema-driven component settings - `GET /v1/technologies[/{technology}]` (ADR-0017).
3. Production serving - `dps serve --frontend DIR`, `$DPS_FRONTEND_DIR`, `make serve` (ADR-0018).

Out: batch apply, autosave (both deferred with reasons in ROADMAP).

## Build order

1. Docs commit: ADR-0017, ADR-0018, ROADMAP, AGENT, AGENTS, CLAUDE, CHANGELOG, HANDOFF, module docs.
2. `dps-api`: `routes/technologies.py`, schemas, tests; `frontend.py` + `create_app(frontend_dir=)`.
3. `dps-cli`: `--frontend` / `$DPS_FRONTEND_DIR`, refusal with `--reload`; `make serve`.
4. `make schema` → `make frontend-api-types`.
5. Frontend: `validationStore` sequence guard, `useAutoValidate`, issue badge in `WizardLayout`.
6. Frontend: `api.listTechnologies` / `getTechnology`, `technologyStore`, `SettingsForm`,
   Components step wiring.
7. `make check`, `make check-frontend`, `pnpm build`, then smoke `dps serve --frontend`.

## Decisions made while building

- Settings: an empty input **removes** the key (plugin default applies), never writes the default.
- Validate on edit skips drafts with no name or no components - the same two issues on every
  keystroke of step 1 teach nothing.
- Suggestions/artifacts are cleared on edit, not auto-refreshed (stale ids 404 per ADR-0015).

- A Technology name not in the installed list is not fetched (no request per keystroke); without
  the list (loading or failed) the store asks the server directly.
- Free-text settings inputs commit on blur, not per keystroke (same trap as the KEY=value textarea).
- The validation, recommendation and generation stores record the draft they answer about
  (`subject`, by identity). `useAutoValidate` clears the latter two only when their subject is not
  the current draft, and skips validating a draft the store is already answering about - so the
  Review step's accept loop (apply → validate → recommend) is not undone by the hook.

## Status

**Done, both gates green** (872 Python / 183 frontend tests; `dps.api` 97%, `dps.cli` 97%).

- `routes/technologies.py`, `frontend.py`, `create_app(frontend_dir=)`, `dps serve --frontend` /
  `$DPS_FRONTEND_DIR`, `make serve`.
- `technologyStore`, `useAutoValidate`, `SettingsForm`, issue status in `WizardLayout`.
- Smoke-tested: built bundle served at `/` and `/wizard/components`, `/v1/nope` stays a JSON 404,
  `/docs` intact, and `max_connections: 0` comes back as a `settings.schema` issue.

Next: PR, merge, delete this scratchpad (its content is in HANDOFF.md / CHANGELOG).
