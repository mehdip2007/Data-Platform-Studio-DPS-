# Handoff

A snapshot of where Data Platform Studio stands, for whoever (human or agent) picks this up next.
See `AGENT.md` for the durable project constitution; this file is the fast-moving complement to it.

## Current progress

Milestones **M1-M6 are complete and merged to `main`**. **M7 - the Wizard** increments 1 and 2
(PR #7) and optimistic concurrency (PR #8, ADR-0016) are merged. **M7 increment 3** - the last one -
is built on the `m7-increment-3` branch (both gates green); its scratchpad is
`HANDOFF-m7-increment-3.md`. Once it merges, M7 is done.
**M8 - the Canvas is built** on `m8-canvas` (PR #10) and `m8-increment-2` (suggestions, generate
and save on the Canvas), both stacked on PR #9. Scratchpads: `HANDOFF-m8-canvas.md`,
`HANDOFF-m8-increment-2.md`. Once they merge, M8 is done.
**M9 - deployment, increment 1** is on `m9-deployment` (stacked on `m8-increment-2`): `dps deploy`
/ `status` / `teardown` from the CLI (ADR-0021) and `/healthz` / `/readyz` (ADR-0022). Scratchpad:
`HANDOFF-m9-deployment.md`.

Nine Python distributions live in one uv workspace under the `dps` namespace package: `dps-core`,
`dps-plugin-sdk`, `dps-validation`, `dps-recommendation`, `dps-generation`, `dps-deployment`, `dps-backend`,
`dps-api`, `dps-cli`. `frontend/` is the Wizard (Vite + React + TS, pnpm 11).

- **M1 - Core**: the immutable Canonical Project Model, codec, JSON Schema, migrations.
- **M2 - Plugin SDK**: manifests, discovery, the `Registry`, `dps plugins`.
- **M3 - Validation**: the rule engine, `dps validate`, the dbt plugin (ADR-0008, ADR-0009).
- **M4 - Recommendation**: verified suggestions, `dps recommend`, the `Advisor` port (ADR-0010).
- **M5 - Artifact Generator**: Docker Compose from plugin templates (ADR-0011).
- **M6 - Backend**: versioned document store and the FastAPI API (ADR-0012, ADR-0013).
- **M9 - Deployment** (increment 1): `dps deploy` / `status` / `teardown` over Docker Compose, CLI
  only (ADR-0021); `/healthz` / `/readyz` (ADR-0022).
- **M7 - Wizard**: guided form → validate → accept a fix → generate → save, with conflict detection
  (ADR-0014, ADR-0015, ADR-0016). Increment 3 adds validate on edit, schema-driven settings over
  `/v1/technologies` (ADR-0017), and `dps serve --frontend` (ADR-0018).

## Next steps

1. Merge PR #9 (`m7-increment-3`). The living documents already say M7 is done.
2. **M8 - Canvas**: both increments built. PRs #9 → #10 → (increment 2) are stacked; merge in that
   order, retargeting each to `main` as the one before it lands.
3. **M9 - deployment**: increment 1 on `m9-deployment`; see `HANDOFF-m9-deployment.md`. Merge
   after PR #11.
4. Cross-cutting, still deferred with reasons: typed project diffing (wanted by conflict
   resolution), authentication (needs a user model ADR), PyPI
   publishing, plugin authoring guide.

## Traps worth knowing (carried from the M7 scratchpad)

- **Zustand selectors returning derived arrays loop forever.** Use `useShallow` for any selector
  that returns a new array or object.
- **Controlled textareas that parse on change wipe themselves.** Parse on blur with `defaultValue`.
- **pnpm 11 build grants** are `allowBuilds: { esbuild: true }` in `pnpm-workspace.yaml`; the pnpm
  10 spellings are silently ignored.
- **`pnpm test` green does not mean `typecheck` green** - vitest does not typecheck. Run
  `make check-frontend`.
- **`vi.fn(() => ...)` infers zero parameters**; declare the ones a test reads back.
- **An early return can swallow a transient notice** (the stale-suggestion bug). Render notices
  above empty states.
- **After any API change**: `make schema` then `make frontend-api-types`; both outputs are committed
  and drift-checked.
- **Stores answering about the draft are latest-request-wins** (a module-level sequence number, and
  `clear()` bumps it). A new store of that kind needs the same guard, or validate-on-edit will let a
  slow response overwrite a fresh one.
- **user-event treats `[` and `{` as key descriptors.** Type `[[` / `{{` to get a literal one.
- **`vi.restoreAllMocks()` does not reset Zustand stores.** Clear every store a test touches in
  `beforeEach`, or an `error` left behind renders an alert in the next test.
- **React Flow in jsdom** needs the `ResizeObserver` / `DOMMatrixReadOnly` / `offsetWidth` stubs in
  `tests/setup.ts`, and still never draws edges (no handle measurement). Test edge behaviour by
  stubbing `ReactFlow` and replaying change objects (`tests/canvas/CanvasCallbacks.test.tsx`).

- **Unverified: a real `docker compose up`.** The suite injects a fake runner; the dev machine had
  no Docker. Try it by hand (README → Deployment) before calling M9 increment 1 proven.

## Known warts

- `ReviewStep` is now thin (validate + the YAML preview + the shared components). The old wart
  about it reading five stores is gone.
- Accepting a suggestion costs three requests (apply, validate, recommend). Fine on loopback.
- The YAML preview in `ReviewStep` is a minimal serializer, not the canonical codec.

## Housekeeping notes

- Untracked-but-intentionally-not-added: `AGENT copy.md`, `claude_code_zai_env.sh`, and tool-config
  directories (`.claude/`, `.serena/`, `.zcode/`, `.github/agents|hooks|skills/`).
- Remote feature branches from merged milestones still exist; not deleted (not requested).
