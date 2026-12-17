# ADR-0019 - Canvas layout lives in `metadata.canvas`

## Status

Accepted - 2026-12-17.

## Context

The Canvas (M8) draws a project as a node graph: one node per component, one edge per connection.
A user who drags a node expects it to be where they left it the next time the project is opened -
on another machine, by a colleague, after a save and a load. So node positions have to be stored
somewhere, and the only thing DPS stores is the canonical project document (ADR-0003, ADR-0012).

That makes this a decision about the canonical model, which is the most expensive thing in the
repository to change:

1. **The core never names a UI concept.** It names no technology (ADR-0003), and by the same
   reasoning it should not know that a project is ever drawn. A `Component.position` field would
   make every consumer - validation, recommendation, generation, the CLI - carry a field that means
   nothing to any of them.
2. **Everything round-trips** (ADR-0004). Whatever holds positions has to survive YAML and JSON
   unchanged, under property tests.
3. **The project already has a place for data the core does not interpret.** `Project.metadata` is
   a `SettingsMapping` - JSON-shaped, deeply frozen, round-tripped - described as "free-form
   project annotations. Not interpreted by the core." Nothing in validation, recommendation or
   generation reads it.

## Decision

### Positions are stored under `metadata.canvas`

```yaml
metadata:
  canvas:
    version: 1
    positions:
      warehouse: { x: 240, y: 80 }
      ingest:    { x: 0,   y: 80 }
```

- `version` is the shape of *this* block, owned by the Canvas, independent of `schema_version`.
  A Canvas that meets a `version` it does not understand ignores the block and lays out from
  scratch. It leaves the block untouched - removing or renaming components does not rewrite it -
  until the user places a node, which replaces it with one this Canvas understands.
- `positions` is keyed by component id. Coordinates are numbers in React Flow's coordinate space
  (top-left origin, unscaled).
- Nothing else lives under `metadata.canvas` in this version. Viewport, zoom, and grouping are not
  persisted (see Future considerations).

**No core change, no schema change, no migration.** The core keeps treating `metadata` as opaque;
`project-model.schema.json` already allows any object there.

### Positions are written only when the user places a node

A component with no stored position is laid out by the Canvas (a deterministic arrangement by
category). That computed position is **not** written into the document. Only a drag, or a
keyboard move, writes one. Opening a Wizard-built project in the Canvas therefore does not change
it - the same rule as settings defaults (ADR-0017): what the user did not choose is not recorded as
if they had.

### The frontend keeps positions consistent with components

Positions are keyed by an id the user can change or delete, so the `projectStore` actions that
change a component id or remove a component also move or remove its position. A position whose
component no longer exists is ignored by the Canvas and dropped the next time the store writes
the block. These are direct edits by the user, like every other form edit - not derivations of the
model - so ADR-0015 is untouched: the server still owns applying suggestions.

### The server never reads it

No rule validates positions, no recommendation proposes them, no generator renders them. If a
future server component needs layout, it reads `metadata.canvas` through a new ADR.

## Alternatives considered

- **A first-class `layout` field on `Project` or `position` on `Component`.** Typed and
  schema-documented, but it puts a UI concept in the core, needs a `schema_version` bump and a
  migration, and every non-UI consumer carries it. Rejected for exactly the reasons ADR-0003 keeps
  technology names out.
- **A sidecar file** (`dps.layout.yaml`) or **a separate table** in the backend. Keeps the document
  pure, but a project is then two things that can drift apart: copy the YAML and the layout is
  lost; the append-only version history (ADR-0012) would need a second history. Rejected.
- **Browser storage only** (localStorage). Free, but positions would not follow the project to
  another browser, a colleague, or a saved version. Rejected.
- **Never persist; always auto-layout.** Simplest, but a user who arranges a 20-node graph loses
  it on reload. Rejected; auto-layout is kept as the fallback for unplaced nodes.

## Consequences

- No Python changes for layout at all. The round-trip guarantee already covers it.
- Moving a node is an edit like any other: it changes the draft, so validate-on-edit re-runs and
  stale suggestions and artifacts are cleared. That is correct (the draft changed) but slightly
  wasteful for a layout-only change; the cost is one loopback request, debounced.
- Saved versions record layout changes. A version whose only difference is a moved node is a real
  version in the append-only history. Saving is explicit, so this is the user's choice.
- `metadata` is no longer purely the user's. A user who hand-edits `metadata.canvas` into a shape
  the Canvas does not understand gets a fresh layout, not an error.
- The frontend's `ProjectDocument.metadata` type must become `Record<string, unknown>`; it was
  declared as `Record<string, string>`, which was never what the model allowed.

## Future considerations

- Viewport and zoom, node groups, collapsed sub-graphs, edge routing: each would be a new key
  under `metadata.canvas` and a bump of its `version`.
- If a second UI-only concern appears (e.g. Wizard progress), it gets its own `metadata.<name>`
  block, not a shared one.
- Reopen this decision if a server component (generation of diagrams, M11 reverse engineering
  producing layout) needs to read or write positions.
