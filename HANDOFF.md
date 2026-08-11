# Handoff

A snapshot of where Data Platform Studio stands, for whoever (human or agent) picks this up next.
See `AGENT.md` for the durable project constitution; this file is the fast-moving complement to it.

## Current progress

Milestones **M1-M6 are complete and merged to `main`** (PRs #1-#6). **M7 - the Wizard** is in
progress on the `m7-wizard` branch: the documentation is written (ADR-0014, `docs/wizard/`, living
docs) and the implementation is next.

Eight Python distributions live in one uv workspace under the `dps` namespace package: `dps-core`,
`dps-plugin-sdk`, `dps-validation`, `dps-recommendation`, `dps-generation`, `dps-backend`,
`dps-api`, `dps-cli`. The `frontend/` directory is a separate Vite + React + TypeScript application,
managed with pnpm — the first non-Python code in DPS.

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
- **M6 - Backend**: `dps-backend` (a versioned document store, append-only, the core's first async
  port) and `dps-api` (FastAPI over the repository and the three engines). Two surfaces that do not
  know about each other: operations (`/v1/validate`, `/v1/recommend`, `/v1/generate`) take a project
  in the body and store nothing; persistence (`/v1/projects/...`) saves and does not validate. The
  wire format is the canonical document - no API-specific project type. `dps serve` binds loopback
  by default. Committed OpenAPI schema with a drift check. See ADR-0012, ADR-0013, `docs/backend/`,
  `docs/api/`.
- **M7 - Wizard (in progress)**: a Vite + React + TS SPA in `frontend/`, the first non-Python code.
  Guided form for beginners: design → validate → read the remedy → edit. The dev server proxies
  `/v1` to `dps serve`; no CORS on the API. API types generated from `openapi.json` with a drift
  check. WCAG 2.1 AA. See ADR-0014 and `docs/wizard/`.

## Completed subtasks (this session)

- Synced `main` with the merged M6 PR (#6). M6 is fully landed — both increments.
- Wrote **ADR-0014** (frontend stack: Vite + React + TS, pnpm, dev proxy, generated API types,
  Zustand + Immer, WCAG 2.1 AA) and added it to the ADR index.
- Wrote `docs/wizard/` (overview, architecture, api, sequence, limitations, future-work).
- Updated living docs: README (status banner, layout table, docs table), ROADMAP (M6 done, M7
  in progress with full scope), AGENT.md (phase, commands, two new architectural facts), CHANGELOG
  (M7 increment 1 block), this file.
- All documentation committed before any frontend code, per the standing convention.

## Next steps

**M7 increment 1 implementation**, in build order that keeps `make check` green throughout:

1. `frontend/` Vite + React + TS scaffold: `package.json`, `vite.config.ts` (proxy), `tsconfig.json`
   (strict), `eslint.config.js` (flat, jsx-a11y), `vitest.config.ts`, `index.html`, `src/main.tsx`
2. `make` targets (`frontend-install`, `frontend-dev`, `frontend-build`, `frontend-test`,
   `frontend-lint`, `frontend-api-types`, `check-frontend`) and a frontend CI job
3. Generated API client (`openapi-typescript` on `openapi.json` → `openapi.d.ts`) + `model.ts`
4. Project-builder store (Zustand + Immer) + validation store + tests
5. Five-step guided wizard UI (meta, components, connections, environments, review) + tests
6. IssueCard / IssueList (four fields: rule, severity, message, remedy) + wire into ReviewStep
7. Integration test + verify `make check` and `make check-frontend` both green
8. Push `m7-wizard`, open PR

Then **M7 increment 2**: recommendations (accept/apply), generation (artifact preview), persistence
(save/load/version history), schema-driven component settings.

## Decisions made this session, worth knowing about

**The frontend stack is Vite, not Next.js.** The README said "Next.js"; PRODUCT.md explicitly said
that was not a commitment and the stack should be decided in an ADR at M7. ADR-0014 records why
Vite wins: DPS is a loopback-bound local tool, not a site — SSR, a Node server, and SEO are all
cost with no benefit here. Vite's dev proxy solves the no-CORS gap without touching the API. The
Canvas (M8) shares the stack (React Flow is React).

**The dev proxy replaces CORS.** The Vite dev server (`:5173`) proxies `/v1` to `dps serve`
(`:8000`). From the browser, every request is same-origin. ADR-0013's "loopback by default, no
auth, no CORS" stance is unchanged — the frontend adds no network listener of its own in production
(it is static files).

**API types are generated and drift-checked.** `openapi-typescript` reads the committed
`openapi.json` and emits `src/api/openapi.d.ts`. `make check-frontend` (and CI) run it in `--check`
mode. This mirrors `make schema-check` — a committed artifact is the source of truth, and a silent
drift is a CI failure.

## Open bugs

None known. `make check` is clean (807 Python tests, 27 skipped, 98.38% coverage). The frontend
suite does not exist yet — it is Phase 2.

## Housekeeping notes

- Untracked-but-intentionally-not-added: `AGENT copy.md`, `claude_code_zai_env.sh`, and tool-config
  directories (`.claude/`, `.serena/`, `.zcode/`, `.github/agents|hooks|skills/`). Leave them
  untracked unless separately asked.
- Local/remote feature branches `m3-validation` and `m4-recommendation` still exist post-merge and
  have not been deleted (not requested).
- The PostgreSQL integration tests' first real CI run came with PR #6 (M6). No issues reported.
