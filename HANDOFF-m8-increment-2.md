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
- `projectStore.loadDocument` announces wholesale replacements; the Canvas carries its selection
  to the same component after an accept or a load.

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

- **Each shared component splits in two.** `SuggestedFixes`, `GenerationPanel` and `SavePanel` each
  export an action and its results (`SuggestFixesButton` / `SuggestedFixesResults`, ...), plus a
  composed whole. The Review step composes action + results to keep its four buttons in one row; the
  Canvas uses the whole. A first attempt put the whole sections inside that row.
- **No new ADR was needed**, as planned: every endpoint, store and rule already existed.
- **Highlighting is focus-driven.** `SuggestionList.onHighlight` fires on the Accept button's focus
  and blur (and hover); the Canvas turns it into `data.spotlighted`, a visible "in selected fix"
  marker, and a change to the node's accessible name. Colour alone would fail WCAG 1.4.1.
- **Selection is carried by the store announcing replacements.** Designs that inferred the
  replacement from the outside were rejected: Immer gives every edit a new object, so identity
  cannot tell a swap from a keystroke. `loadDocument` is the one swap, so it announces it
  (`onReplace`); `carrySelection` maps the selection by component id, or by what a connection
  connects.
- **A regression the unchanged Review tests caught:** the first `SuggestFixesButton` dropped the
  "disabled until the project is named" rule. Restored - which is why the Review tests were required
  to pass unchanged.

## Status

**Built, both gates green** (258 frontend / 873 Python tests). The shared components are at 100%
lines and branches; the Review step's 15 tests pass unchanged.

Next: PR stacked on PR #10. After the M8 PRs merge, delete the two M8 scratchpads (their content is
in HANDOFF.md / CHANGELOG / `docs/canvas`).
