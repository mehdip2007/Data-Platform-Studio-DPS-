# Canvas - Future Work

## Done in increment 2

- **Suggestions on the graph.** A suggestion names the components it touches; its nodes are
  highlighted, and it is accepted from the side panel through `POST /v1/recommend/apply`
  (ADR-0015). No local application.
- **Generate and save from the Canvas**, over `generationStore` and `persistenceStore`, through
  components shared with the Wizard's Review step (`GenerationPanel`, `SavePanel`).

## Next candidates

- **Graph-aware auto-layout** (e.g. elkjs) as an explicit "tidy up" action that writes positions
  only when the user asks.

## Later

- Viewport/zoom persistence, node groups, collapsed sub-graphs - new keys under `metadata.canvas`
  and a bump of its `version` (ADR-0019).
- Environments as an overlay (which components each environment overrides) once per-environment
  overrides exist in the model.
- Multi-select operations (move, delete) beyond what React Flow gives for free.

## What would reopen a decision

- A measured latency problem on accept → reconsider optimistic application (ADR-0015, ADR-0020).
- A server component needing layout (diagram export, M11 reverse engineering) → ADR-0019.
