# Canvas - Overview

The Canvas is DPS's second front-end: a node graph for the experienced user who already knows what
their platform is made of and wants to draw it rather than answer a form. Each component is a
node; each connection is an edge labelled with its role.

It is a view over **the same draft** as the Wizard ([ADR-0020](../architecture/ADR/ADR-0020-the-canvas.md)).
Switch between `/wizard` and `/canvas` at any time; nothing is converted, copied or lost. A project
started in one is finished in the other.

## Starting it up

Exactly as the Wizard ([Wizard overview](../wizard/overview.md)): `make serve` and open
`http://127.0.0.1:8000/canvas`, or run `dps serve` and `pnpm dev` in two terminals for hot reload.

## What a user does

1. **Add a component** with the "Add component" button. It appears as a node, selected, with its
   fields in the side panel - the same fields as the Wizard's Components step, including the
   schema-driven settings form (ADR-0017).
2. **Connect two components** by dragging from one node's handle to another's, or - without a
   pointer - with "Connect to..." in the side panel. A new connection's role is `depends-on`;
   change it in the panel.
3. **Arrange** nodes by dragging them, or by selecting one and using the arrow keys. Positions are
   saved in the project under `metadata.canvas` ([ADR-0019](../architecture/ADR/ADR-0019-canvas-layout-in-metadata.md)).
4. **Delete** a node or edge with Delete / Backspace, or the panel's Remove button. Deleting a
   component deletes its connections too.
5. **Read the issues.** Validate-on-edit runs exactly as in the Wizard. Each node shows its issue
   count; the side panel lists the selected component's issues with their remedies.
6. **Fix, generate, save.** The side panel's **Fixes** section asks for suggested fixes - the nodes
   a suggestion touches are highlighted - and accepts them. **Generate** previews the artifacts;
   **Save version** stores the draft, with version history and conflict handling. These are the
   same components the Wizard's Review step shows, over the same draft.

## The rule that shapes everything

The Canvas never holds a second copy of the project. React Flow is *controlled*: its nodes and
edges are computed from `projectStore` on every render, and every change React Flow reports is
turned into a `projectStore` action. If the Canvas and the Wizard ever disagree, there is a bug.

## Where to go next

- [architecture.md](architecture.md) - the components, the store boundary, and what is shared with
  the Wizard
- [sequence.md](sequence.md) - what happens on a drag, a connect, a delete
- [api.md](api.md) - the endpoints it uses (none new)
- [limitations.md](limitations.md) and [future-work.md](future-work.md)
