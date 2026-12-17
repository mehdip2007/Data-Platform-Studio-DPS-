# Canvas - Sequences

## Opening the Canvas on a Wizard-built draft

```
User -> /canvas
CanvasView -> graph.toNodes(project, report)
  component has metadata.canvas.positions[id]?  yes -> that position
                                                no  -> defaultPosition (category column)
CanvasView -> <ReactFlow nodes edges>
(nothing is written: computed positions are not recorded - ADR-0019)
```

## Dragging a node

```
User drags node 2
React Flow -> onNodesChange [{type: position, id: "c2", dragging: true, position}]  (many)
CanvasView -> local dragging["c2"] = position              (node follows the pointer)
User drops
React Flow -> onNodesChange [{type: position, id: "c2", dragging: false}]
CanvasView -> projectStore.setPosition("warehouse", x, y)
projectStore -> metadata.canvas = {version: 1, positions: {..., warehouse: {x, y}}}
useAutoValidate -> (new draft) clear stale suggestions/artifacts, debounce, POST /v1/validate
```

Moving with the arrow keys on a selected node produces the same `position` change with
`dragging: false` (or undefined), so it takes the same path.

## Connecting two components

```
User drags from "ingest" handle to "warehouse"      | or: side panel "Connect to..." (keyboard)
React Flow -> onConnect {source: "c0", target: "c1"} |   SidePanel -> target, role
CanvasView -> connectionRefusal? self-loop or duplicate -> say why (live region), stop
CanvasView -> projectStore.addConnection({source: "ingest", target: "warehouse", role: "depends-on"})
CanvasView -> select the new edge (panel shows its role select)
useAutoValidate -> POST /v1/validate  (a wrong role is an issue, not a refused edge)
```

## Deleting a component

```
User focuses node, presses Delete                   | or: side panel Remove
React Flow -> onNodesChange [{type: remove, id: "c1"}]
CanvasView -> projectStore.removeComponent(1)
projectStore -> remove component 1, every connection to or from it, its position
useAutoValidate -> POST /v1/validate
```

## Renaming a component

```
User edits ID in side panel: "db" -> "warehouse"
SidePanel -> projectStore.updateComponent(index, {id: "warehouse"})
projectStore -> component.id = "warehouse"
             -> connections with source/target "db" now "warehouse"
             -> metadata.canvas.positions.db moved to .warehouse
Node keyed by index: not remounted, keeps focus and position
```

## Accepting a suggested fix (shared with the Review step)

```
User tabs to a suggestion's Accept button
SuggestionList -> onHighlight(["ingest", "db"])
CanvasView     -> spotlight = {ingest, db}; those nodes show "in selected fix"
User presses Enter
useAcceptSuggestion -> POST /v1/recommend/apply { project, suggestion_id }   (the change is made in Python - ADR-0015)
                   -> projectStore.loadDocument(derived)
projectStore    -> onReplace(before, derived)
CanvasView      -> carrySelection: the selected component is found again by id
useAcceptSuggestion -> POST /v1/validate (derived)  -> the issue visibly goes
                   -> POST /v1/recommend (derived)  -> every old id is stale, so re-suggest
```
