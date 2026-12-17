# Canvas - Architecture

## Where it sits

```
frontend/src/
  App.tsx                      routes: /wizard/*, /canvas (lazy)
  AppLayout.tsx                header, view switch, validation status, useAutoValidate (once)
  wizard/                      unchanged, minus the header it now shares
  canvas/
    CanvasView.tsx             <ReactFlow> controlled from projectStore; side panel
    graph.ts                   pure: draft -> nodes/edges, default layout, positions
    ComponentNode.tsx          the custom node: id, technology, category, issue count
    SidePanel.tsx              add component, edit selected component/connection, connect-to
  components/ComponentFields.tsx   the component form, shared by the Wizard step and the panel
  state/projectStore.ts        + setPosition, renameComponent keeps positions/connections in step
```

The Canvas is a route in the one `frontend/` app (ADR-0020). It adds no store. It reads
`projectStore`, `validationStore` and `technologyStore`, exactly as the Wizard does.

## Controlled React Flow

`graph.ts` is a pure function of the draft and the validation report:

- `toNodes(project, report, selected)` - one node per component, `id` = component index key,
  position from `metadata.canvas.positions[component.id]` (ADR-0019) or the default layout.
- `toEdges(project, selected)` - one edge per connection, labelled with its role.
- `defaultPosition(project, index)` - columns by `StackCategory` in pipeline order (storage and
  streaming left, visualization right), rows by order within the column. Deterministic, so the same
  draft always lays out the same way and tests can rely on it.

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
component in the side panel therefore does not remount its node, and `renameComponent` updates
connections and the stored position so the rename is invisible to the graph.

## Store changes

All are user edits, not model derivations (ADR-0015 is untouched):

- `setPosition(componentId, x, y)` - writes `metadata.canvas = {version: 1, positions}`, keeping any
  other `metadata` keys, and drops positions for ids that no longer exist.
- `removeComponent(index)` - also removes connections whose source or target was that component,
  and its position. The Wizard benefits too: removing a component used to leave dangling
  connections for validation to report.
- `renameComponent(index, id)` - `updateComponent` for the id field routes here; connections and
  position follow the rename.

## Accessibility

See [ADR-0020](../architecture/ADR/ADR-0020-the-canvas.md). Nodes and edges are focusable with
accessible names; the side panel offers a non-pointer path for every structural edit; issue counts
are text. React Flow's `ariaLabelConfig` messages are left at their defaults.

## Testing

jsdom has no layout, so tests do not assert positions on screen. They assert on:

- `graph.ts` as pure functions (layout, positions, labels);
- the store after a React Flow callback is invoked;
- roles and accessible names, driven by keyboard where the behaviour is keyboard behaviour.

`tests/setup.ts` provides minimal `ResizeObserver` and `DOMMatrixReadOnly` stand-ins, which React
Flow needs to mount.
