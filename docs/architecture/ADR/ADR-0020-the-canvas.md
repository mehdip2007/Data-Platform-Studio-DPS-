# ADR-0020 - The Canvas: React Flow over the shared draft

## Status

Accepted - 2026-12-17.

## Context

M8 adds the Canvas: a node-graph editor for the experienced user, who already knows what a
lakehouse is made of and finds a five-step form slow. ADR-0014 chose Vite + React + TypeScript
partly because the Canvas would need React Flow. Three things still had to be decided before code:

1. **How the Canvas relates to the Wizard.** Two front-ends over one model (ADR-0003) could mean
   two apps, two stores, or one draft shown two ways.
2. **Whether the Canvas computes model changes.** A graph editor is the place where
   "optimistic local edits" are most tempting - dragging an edge feels like it should take effect
   in the browser. ADR-0015 settled that *applying a suggestion* is a server operation, and said a
   Canvas wanting optimistic application would reopen it.
3. **Accessibility.** The target is WCAG 2.1 AA (ADR-0014, PRODUCT.md). A pointer-driven graph is
   the hardest UI in the product to make keyboard-operable, and 2.1.1 (Keyboard) is not optional.

## Decision

### One app, one draft, two views

The Canvas is a route, `/canvas`, in the existing `frontend/` app - not a second app. It reads and
writes the same `projectStore` the Wizard does, and shows the same validation status. A user can
switch between `/wizard/...` and `/canvas` at any time and sees the same draft. The header links
both.

The validation, recommendation, generation, persistence and technology stores are shared
unchanged. `useAutoValidate` moves from `WizardLayout` to a layout that wraps both views, so it is
mounted once whichever view is showing.

### React Flow (`@xyflow/react`) renders the graph

- A component is a node; a connection is an edge labelled with its role. Node positions come from
  `metadata.canvas.positions` (ADR-0019), else a deterministic layout by category.
- React Flow's internal node/edge state is **derived** from the draft on every render, never a
  second source of truth. React Flow's change events are translated into `projectStore` actions;
  the store is the only thing that is updated.
- React Flow's built-in delete-key handling is routed through the same store actions, so deleting
  a node removes the component (and its connections and position) exactly as the Wizard's Remove
  button does.

### Structural edits are direct edits; suggestions stay on the server

Adding a component, drawing a connection, deleting either, moving a node and editing fields are
**user edits**, the same kind of edit the Wizard's form makes through `projectStore`. They are not
model derivations: the browser records what the user did; the server decides whether it is valid
(validate-on-edit). This does not reopen ADR-0015.

The Canvas does **not** apply suggestions locally. Suggestions are not part of increment 1; when
they arrive on the Canvas, they go through `POST /v1/recommend/apply` like the Wizard's.

A newly drawn connection gets the role `depends-on`, the least specific role in `ConnectionRole`,
and is selected so the user can change it. A role that does not fit is a validation issue, not a
refused edge.

### Every pointer action has a keyboard path

- Nodes and edges are focusable (React Flow's `nodesFocusable` / `edgesFocusable`), with an
  accessible name: the component id, technology and issue count; the connection's source, role and
  target.
- Enter or Space on a focused node selects it and opens the side panel. Arrow keys move a selected
  node (React Flow's built-in), which writes its position like a drag.
- Delete / Backspace removes the focused node or edge.
- The side panel is the non-pointer alternative for every structural edit: "Add component",
  and on a selected component a "Connect to..." form (target and role) that creates the same
  connection a drag would. A user never *has* to drag.
- Issues are shown on nodes as text (a count), not colour alone, and are listed in the side panel.
- `eslint-plugin-jsx-a11y` stays in CI; tests drive the Canvas by keyboard and by role.

## Alternatives considered

- **A separate Canvas app or package.** Cleaner separation, but two builds to serve (ADR-0018 serves
  one directory), two copies of every store, and a draft that cannot move between the views.
  Rejected.
- **React Flow's own state (`useNodesState`) as the source of truth, synced to the store.** The
  library's default pattern, but it is two sources of truth with a sync between them - exactly the
  shape that loses edits. Rejected; React Flow is controlled from the store.
- **Optimistic local application of suggestions on the Canvas.** Would make accept feel instant,
  but needs a TypeScript `Suggestion.apply` - a second implementation of model derivation
  (ADR-0015). Rejected; nothing has shown the round trip is too slow on loopback.
- **Another graph library** (Cytoscape.js, D3, elkjs-only). React Flow is the one ADR-0014 and the
  README named, is React-native, and has built-in keyboard support for nodes and edges. Others would
  need their own React and accessibility layers. Rejected.

## Consequences

- One new runtime dependency, `@xyflow/react` (MIT). Its CSS is imported once by the Canvas.
- jsdom lacks `ResizeObserver` and `DOMMatrixReadOnly`; the test setup has to provide minimal
  stand-ins. Tests assert on the store and on roles, not on pixel positions.
- The bundle grows by React Flow (~50 kB gzipped). The Canvas route is lazy-loaded so the Wizard
  does not pay for it.
- Anything the Canvas can do, the Wizard can do, and vice versa, except placing nodes. There is no
  Canvas-only model concept.

## Future considerations

- Suggestions on the Canvas (highlight the affected nodes, accept from the side panel) - through
  ADR-0015's endpoint.
- Generation and save/load from the Canvas; today the user switches to the Wizard's Review step,
  which works because the draft is shared.
- Auto-layout beyond the category columns (e.g. elkjs), and "tidy up" as an explicit action.
- Reopen the "no optimistic application" part only with a measured latency problem.
