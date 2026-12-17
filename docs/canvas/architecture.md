# Canvas - Architecture

## Where it sits

```
frontend/src/
  App.tsx                      routes: /wizard/*, /canvas (lazy)
  AppLayout.tsx                header, view switch, validation status, useAutoValidate (once)
  wizard/                      unchanged, minus the header it now shares
  canvas/
    CanvasView.tsx             <ReactFlow> controlled from projectStore; side panel
    graph.ts                   pure: draft -> nodes/edges, accessible names, connection refusals
    layout.ts                  pure: read/write metadata.canvas, default category-column layout
    ComponentNode.tsx          the custom node: id, technology, category, issue count
    SidePanel.tsx              add component, edit selected component/connection, connect-to;
                               then Fixes, Generate and Save - the Review step's shared components
  components/ComponentFields.tsx   the component form, shared by the Wizard step and the panel
  components/TechnologyNotice.tsx  "no plugins installed" / "listing failed"
  state/projectStore.ts        + setPosition; id changes and removals carry connections/positions
```

The Canvas is a route in the one `frontend/` app (ADR-0020). It adds no store. It reads
`projectStore`, `validationStore` and `technologyStore`, exactly as the Wizard does.

## Controlled React Flow

`graph.ts` and `layout.ts` are pure functions of the draft and the validation report:

- `toNodes(project, report, selection, dragging)` - one node per component, id `c<index>`,
  position from `metadata.canvas.positions[component.id]` (ADR-0019) or the default layout, and an
  `ariaLabel` of id, technology, category and issue count.
- `toEdges(project, selection)` - one edge per connection, id `e<index>`, labelled with its role. A
  connection naming a component that does not exist is not drawn (validation reports it).
- `defaultPosition(project, index)` - columns by `StackCategory` in pipeline order (storage and
  streaming left, visualization right), empty columns skipped, rows by order within the column.
  Deterministic, so the same draft always lays out the same way and tests can rely on it.
- `connectionRefusal(project, connection)` - a self-loop or an exact duplicate. These are not
  validation rules: the core refuses to *construct* such a project, so the server would answer
  `422 invalid_document` instead of an issue. The Canvas does not create a document that cannot be
  a project, and says why in a live region.

A suggestion the user is looking at marks the nodes it would change: `toNodes` takes the set of
component ids in its `data.spotlighted`, the node shows "in selected fix", and the node's accessible
name says so too. The set comes from `SuggestionList`'s `onHighlight`, which fires on the Accept
button's focus and hover.

`CanvasView` passes those to `<ReactFlow nodes edges>` and handles three callbacks:

| React Flow event | Store action |
|---|---|
| `onNodesChange` - `position` with `dragging: false` | `setPosition(id, x, y)` |
| `onNodesChange` - `remove` | `removeComponent(index)` (also removes its connections and position) |
| `onNodesChange` - `select` | local `selected` state (not part of the draft) |
| `onEdgesChange` - `remove` | `removeConnection(index)` |
| `onConnect` | `addConnection({source, target, role: "depends-on"})` |

Intermediate drag positions (`dragging: true`) are kept in local component state so the node
follows the pointer, and committed once on drop. Writing every pixel into the draft would restart
the validate-on-edit debounce on every frame for no benefit.

## Node identity

React Flow needs stable node ids, but a component's `id` is editable. Nodes are keyed by the
component's **index** in `project.components`; the visible label is the component id. Renaming a
component therefore does not remount its node, and `updateComponent` carries connections and the
stored position along with an id change, so the rename is invisible to the graph.

## Store changes

All are user edits, not model derivations (ADR-0015 is untouched):

- `setPosition(componentId, {x, y})` - writes `metadata.canvas = {version: 1, positions}`, keeping
  any other `metadata` keys, and drops positions for ids that no longer exist.
- `removeComponent(index)` - also removes connections whose source or target was that component,
  and its position. The Wizard gets this too: removing a component used to leave connections that
  made the whole document unparseable (`422`) rather than merely invalid.
- `updateComponent(index, {id})` - connections and position follow an id change. Both actions skip
  the carry-along when another component still holds the old id (a duplicate the user is fixing),
  and leave a layout block of an unknown `version` untouched.

## Accessibility

See [ADR-0020](../architecture/ADR/ADR-0020-the-canvas.md). Nodes and edges are focusable with
accessible names; the side panel offers a non-pointer path for every structural edit - including
reaching an edge, since a selected component lists its connections as buttons; issue counts are
text. React Flow's `ariaLabelConfig` messages are left at their defaults.

## The rest of the loop is shared with the Review step

The side panel's **Fixes**, **Generate** and **Save** sections are `SuggestedFixes`, `GenerationPanel`
and `SavePanel` - the components the Wizard's Review step renders, over the same stores. There is no
Canvas-specific suggest, generate or save logic.

A wholesale replacement of the draft (an accepted fix, a loaded version, a conflict resolved) can
insert or remove components, so a selection held by index would point at a different component.
`projectStore.loadDocument` announces every replacement through `onReplace(before, after)`, and
`CanvasView` maps its selection with `carrySelection` - by component id, or by what a connection
connects. A selection whose component is gone is cleared.

## The shared chrome

`AppLayout` wraps both views: the `DPS` title, a "Views" nav (Wizard / Canvas, `aria-current`), the
polite-live validation status, and the one `useAutoValidate`. `WizardLayout` keeps only the step
nav and Prev/Next. The Canvas route is `React.lazy`, so React Flow is a separate chunk (~65 kB
gzipped) the Wizard never downloads.

## Testing

jsdom has no layout, so tests do not assert positions on screen. They assert on:

- `graph.ts` and `layout.ts` as pure functions (`tests/canvas/graph.test.ts`, `layout.test.ts`);
- the store after each React Flow callback, with React Flow stubbed so the exact change objects a
  drag or pointer connection would send can be replayed (`CanvasCallbacks.test.tsx`);
- roles and accessible names with the real React Flow, driven by keyboard (`CanvasView.test.tsx`).
  React Flow draws edges only after measuring handles, which jsdom cannot, so edges are reached
  through the side panel in these tests - the same path a keyboard user has.

`tests/setup.ts` provides minimal `ResizeObserver` and `DOMMatrixReadOnly` stand-ins, which React
Flow needs to mount.
