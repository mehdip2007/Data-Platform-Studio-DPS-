# Wizard - Future Work

What is deferred, in rough order of when it comes back. Each item names the milestone or increment
that will pick it up, and the reason it was not done now.

## Done in increment 3

Schema-driven component settings (ADR-0017), production serving (ADR-0018), and validate on edit
moved out of this file and into [limitations.md](limitations.md), which describes their edges.

## Settings forms beyond flat schemas

Nested objects as fieldsets, `$ref` resolution, `oneOf` as a choice. Each needs a plugin that
actually ships such a schema before it is worth the code.

## Batch apply, and autosave

Both still deferred for the reasons in [the API's future work](../api/future-work.md) and
[limitations](limitations.md): batch apply needs a partial-success response type, and autosave needs
a retention decision before it can fill an append-only history.

## Packaged Wizard

Bundling the build into a published distribution so `dps serve` serves it with no flag - at the
first PyPI release (ADR-0018).

## Client-side pre-validation

Validation now runs on edit (debounced), so every pause in typing round-trips to the API. For a local server on loopback that is fast, but catching the most common
errors client-side (duplicate component ids, a connection pointing at a nonexistent component, a
missing required field) would give instant feedback without the round trip.

Note that this only becomes a question once validation is automatic. It is not a reason to delay
validating on edit - the round trip is cheap on loopback - it is a refinement of it.

The risk is drift: a rule duplicated in TypeScript can disagree with the Python source of truth.
The resolution is to pre-validate only the structural rules the model itself enforces (the
invariants in `Project.with_*`), which are stable and few, and leave the compatibility rules
(category-level "X without Y"), technology rules, and settings rules to the server. This is a
design question for increment 2 or later, not a settled plan.

## Resolving a conflict without losing work

Conflict *detection* landed with ADR-0016: the Wizard sends `If-Match`, and a save that would
revert someone else's is refused with the version to load.

Resolution is still crude. "Load version 9" replaces the draft wholesale, so a user with unsaved
edits must copy them out by hand first. What is wanted is a diff between their draft and the newer
version, and a guided reapply — which needs typed project diffing.

A smaller step first: keep the refused draft in the store alongside the loaded version, so
"load theirs" is undoable rather than destructive.

## The Canvas (M8)

The Wizard is a form; the Canvas is a node graph. They share the same stack (ADR-0014) and the same
model — a project designed in the Wizard is one a Canvas user can open, and vice versa. M8's
decisions are its own (layout, canvas-position persistence, keyboard navigation of a graph), but
the Wizard's state shape is designed to carry forward: the canonical document the store builds is
exactly what the Canvas will render as nodes and edges.

## Accessibility beyond the floor

WCAG 2.1 AA is the floor (ADR-0014), not the ceiling. Specific hard problems deferred to the
relevant milestone:

- **Keyboard navigation of a node graph** (M8) — a graph is one of the harder things to make
  screen-reader-legible. The Wizard sidesteps this by being a form; the Canvas cannot.
- **Issue location linking** — clicking an issue's `components[]` or `path` to jump to the
  offending field in the form. The data is there (`path` is a JSON pointer); the wiring is future
  work.
- **Reduced-motion preferences** — respecting `prefers-reduced-motion` for any transitions. The
  Wizard's current form is mostly static, but this becomes load-bearing with the Canvas.

## Internationalization

The UI is English-only. DPS's terminology is load-bearing ([PRODUCT.md](../../PRODUCT.md)) and a
translation would need to carry the same precision ("component", "connection with a role",
"issue with a severity and a remedy"). i18n is not planned until there is a user who needs it; the
architecture (no hard-coded strings in the long run) should not make it impossible, but it is not a
near-term concern.
