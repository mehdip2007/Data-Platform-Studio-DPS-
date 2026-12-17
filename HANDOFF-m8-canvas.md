# Handoff - DPS M8 increment 1 (the Canvas: view and structural edits)

**Branch:** `m8-canvas`, off `m7-increment-3` (PR #9 not yet merged - rebase onto `main` after).

Read `AGENT.md` → `HANDOFF.md` first; this does not repeat them.

## Scope

- `/canvas` route, lazy-loaded; shared `AppLayout` header (Wizard/Canvas switch, validation
  status, `useAutoValidate` mounted once).
- React Flow (`@xyflow/react`) controlled from `projectStore` (ADR-0020): nodes = components,
  edges = connections labelled with role; default layout by category column.
- Positions in `metadata.canvas = {version: 1, positions: {<id>: {x, y}}}` (ADR-0019), written only
  on drop / keyboard move.
- Side panel: add component; edit selected component (shared `ComponentFields`, incl. settings
  form) or connection (role, source, target); "Connect to..."; Remove; selected component's issues.
- Store: `setPosition`; `removeComponent` drops its connections and position; `renameComponent`
  carries connections and position.

Out: suggestions / generation / save on the Canvas, auto-layout, viewport persistence,
environments on the graph.

## Build order

1. Docs commit (this file, ADR-0019, ADR-0020, `docs/canvas/`, living docs).
2. `pnpm add @xyflow/react`; jsdom stubs in `tests/setup.ts`.
3. `ProjectDocument.metadata` → `Record<string, unknown>`; store actions + tests.
4. `canvas/graph.ts` (pure) + tests.
5. Extract `ComponentFields` from `ComponentsStep`; `AppLayout`; routes.
6. `CanvasView`, `ComponentNode`, `SidePanel` + tests (keyboard and roles).
7. `make check`, `make check-frontend`, `make frontend-build`; smoke `/canvas` via `dps serve`.

## Decisions made while building

- `graph.ts` (nodes/edges/labels/refusals) and `layout.ts` (metadata.canvas, default layout) are
  separate pure modules; `projectStore` imports `layout.ts` inside its producers.
- No `renameComponent` action: `updateComponent` carries connections and position on an id change.
  Carry-along is skipped when another component still holds the old id; the empty id is treated
  like any other, so clearing and retyping an ID keeps everything attached.
- A `metadata.canvas` of an unknown `version` is never rewritten by removes or renames - only a
  user placing a node replaces it (ADR-0019 updated to say so).
- Self-loops and exact duplicate edges are refused in the Canvas: the core rejects them at
  construction, so the API would 422 rather than report an issue.
- React Flow draws edges only after measuring handles, which jsdom cannot; the side panel lists a
  component's connections as buttons (also the keyboard path), and edge callbacks are tested by
  stubbing `ReactFlow`.
- `ValidationStatus` and `useAutoValidate` moved from `WizardLayout` to the new `AppLayout`.

## Status

**Built, both gates green** (240 frontend / 873 Python tests). `make frontend-build` produces a
separate `CanvasView` chunk (~65 kB gzipped); smoke-tested `/canvas` and its assets through
`create_app(frontend_dir=...)`, and a save/load round-trip of `metadata.canvas`.

Next: PR, then increment 2's docs.
