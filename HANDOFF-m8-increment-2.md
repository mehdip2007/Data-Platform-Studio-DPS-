# Handoff - DPS M8 increment 2 (suggestions, generate and save on the Canvas)

**Branch:** `m8-increment-2`, off `m8-canvas` (PR #10, which is stacked on PR #9).

Read `AGENT.md` → `HANDOFF.md` first; this does not repeat them.

## Scope

- Share the Review step's pieces as components both views render: `SuggestedFixes`
  (suggest + list + accept loop), `GenerationPanel` (generate + `ArtifactPreview`),
  `SavePanel` (`Save version`, confirmation, conflict, `VersionHistory`), and the
  accept loop as a hook, `useAcceptSuggestion`.
- Canvas side panel: a **Fixes** section (suggestions for the whole project; the
  components a suggestion touches are named, and its nodes are highlighted) and a
  **Generate / Save** section. A selected component with issues offers its fixes first.
- `projectStore.loadDocument` keeps the Canvas selection pointing at the same component
  after an accept or a load.

Out: auto-layout ("tidy up"), viewport persistence, environments on the graph.

## No new ADR

No endpoint, port, package or format changes. ADR-0020 already records that Canvas
suggestions go through `POST /v1/recommend/apply` and are never applied locally; this
increment implements that sentence.

## Build order

1. Docs commit (this file; ROADMAP, AGENT, AGENTS, CLAUDE, CHANGELOG, HANDOFF,
   `docs/canvas/*`, `docs/wizard/architecture.md`).
2. `useAcceptSuggestion` hook; `loadDocument` keeps a selection.
3. `SuggestedFixes`, `GenerationPanel`, `SavePanel`; `ReviewStep` renders them
   (existing Review tests stay green, unchanged).
4. Canvas: Fixes and Generate/Save sections; suggestion highlighting in `graph.ts`.
5. Tests; `make check`, `make check-frontend`, `make frontend-build`; smoke.

## Decisions made while building

(none yet)

## Status

Docs written; implementation not started.
