# Canvas - Limitations

What increment 1 deliberately does not do, and why.

## Suggestions, generation and saving are on the Wizard

The Canvas edits and validates. Accepting a suggestion, previewing artifacts and saving are on the
Wizard's Review step. The draft is shared, so this is a view switch, not lost work. Bringing them
onto the Canvas is UI work over existing endpoints ([future-work](future-work.md)).

## Layout is simple

Unplaced nodes go into columns by category. There is no graph-aware layout (crossing minimisation,
ranks by connection direction) and no "tidy up" action. A user who wants an arrangement drags it,
and it is kept.

## Viewport and zoom are not saved

Only node positions persist ([ADR-0019](../architecture/ADR/ADR-0019-canvas-layout-in-metadata.md)).
The view fits the graph each time the Canvas opens.

## A layout change is a draft change

Moving a node changes the document, so validate-on-edit runs and stale suggestions are cleared,
and a save after only moving nodes is a new version. This is honest (the document did change) but
not free.

## Edges cannot be focused until they are drawn

React Flow draws an edge once it has measured both nodes' handles. Until then (and in a layout-less
test environment) the edge is not in the tab order. Every connection is still reachable from the
side panel: a selected component lists its connections as buttons.

## Self-connections and exact duplicates are refused, not reported

Everywhere else the Canvas lets the server judge. These two the core cannot represent at all - the
API would answer `422` rather than an issue - so the Canvas refuses them and says why.

## Environments are not on the Canvas

Environments are not part of the graph. Edit them in the Wizard's Environments step.

## Volumes, ports and secrets have no inputs

As in the Wizard: they are carried through from a loaded document but cannot be edited from either
view yet.

## No authentication

Inherited from the API: `dps serve` binds loopback and must not face a network you do not control.
