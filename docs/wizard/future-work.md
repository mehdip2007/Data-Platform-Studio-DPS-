# Wizard - Future Work

What is deferred, in rough order of when it comes back. Each item names the milestone or increment
that will pick it up, and the reason it was not done now.

## M7 increment 2 — the rest of the loop

The first increment is the teaching loop: design → validate → read the remedy. The second
increment closes it:

- **Recommendations.** `/v1/recommend` is built and typed. The UI offers each suggestion (with its
  summary and affected components) and a one-click **Accept** that applies the `Project.with_*`
  derivation client-side, then re-validates to show the result. A suggestion the server rejected
  (it would introduce a new error) is shown as rejected with the reason — never hidden.
- **Generation.** `/v1/generate` is built and typed. The UI shows the rendered artifacts (the
  Docker Compose file, at minimum) with a download or copy button. The validation gate still
  applies: the Generate button is disabled until the draft is error-free.
- **Persistence.** `/v1/projects/...` is built and typed. Save, load, list, version history, and
  delete. The "two version numbers" distinction (the author's string vs. the repository's
  monotonic counter — see [the backend overview](../backend/overview.md)) must be rendered
  honestly: a version list shows both, and rollback names the exact `version_number` it loads and
  re-saves.

## Schema-driven component settings

Today the Components step captures structural fields and offers a free-form fallback for
plugin-specific `settings`. The goal is a settings form generated from the plugin's JSON Schema —
the right input for the right type, with the right validation — so a beginner never has to hand-write
JSON.

This depends on the Wizard being able to ask "what plugins are installed and what are their
settings schemas?" That endpoint does not exist yet; it is likely the first new API surface
increment 2 needs. The plugin SDK already has the schemas (M2's `SettingsSchemaResolver`); they
just need an HTTP exposure.

## Production build serving

`vite build` produces static files; how they are served is open. Options:

- **`dps serve --frontend`** — FastAPI serves the built bundle as static files, single process,
  single port. The simplest story for a local tool.
- **Separate static server** — a CDN or static host for a future public deployment (which would
  reopen [ADR-0014](../architecture/ADR/ADR-0014-frontend-stack.md)'s SPA-vs-SSR question).

The first option fits DPS's local-first stance; the second is only relevant if DPS ever has a
hosted offering, which it does not ([PRODUCT.md](../../PRODUCT.md)).

## Client-side pre-validation

Today validation is on demand: the user presses Validate on the Review step, and that is the only
request. Increment 2 is expected to validate as the draft changes, and at that point every edit
round-trips to the API. For a local server on loopback that is fast, but catching the most common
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
