# Validation Engine - Future Work

Ordered by what unblocks the most. Each entry says what it waits on, because several are cheap to
write and expensive to write early.

## Next milestone (M4 - Recommendation)

### Turn a remedy into a proposed change

Every issue already carries a `remedy` in prose. The recommendation engine's job is to turn that
into an actual change to the model — a new component, a new connection, a corrected setting — that
a user can review, accept or discard.

This is why `dps validate --fix` does not exist. A validator that edits projects is two subsystems
sharing a name, and the immutable model makes "propose a derived project and diff it" the natural
shape.

**Waits on:** nothing. It is the next milestone, and the rule set is the input it needs.

### Rules as recommendation triggers

`deps.warehouse-without-source` says a warehouse has nothing loading into it. The recommendation
engine can go further: given the components already present, suggest *which* one should write to
it. The rule ids are the stable hook for that mapping.

**Waits on:** M4's design. Worth keeping rule ids stable in the meantime, which they are by
contract.

## Soon after

### Suppression, and severity overrides

The first real complaint will be "I disagree with this rule". Both suppression (`ignore:
[deps.scheduler-orchestrates-nothing]`) and promotion (treat this warning as an error in CI) are
straightforward, and both are *configuration*.

**Waits on:** a decision about where DPS configuration lives, and how it composes with
`--plugin-path` and environment variables. That decision deserves an ADR of its own rather than
arriving as a flag.

### `--json` output

For CI annotations, editor integration, and the eventual frontend. The `Issue` fields were chosen
with serialization in mind, so this is mostly rendering.

**Waits on:** a consumer. Inventing the shape first usually means inventing the wrong one — and it
should cover every command uniformly rather than being bolted onto `validate`.

### Namespacing plugin rule ids

`plugins/dbt` prefixes its rules with `dbt.` by convention; nothing enforces it, and two plugins
could collide. Prefixing with the technology at the registry boundary is a small change.

**Waits on:** more than two plugins, so the fix is informed by real ids.

## Later

### Environment-aware rules

"This override is invalid in production", "a `PUBLIC` port in a production environment needs an
explicit acknowledgement". Genuinely useful, and currently impossible.

**Waits on:** per-environment component overrides, which need their own ADR on merge semantics
(see the project-model future work).

### Project-level plugin rules

A plugin that wants to say something about the architecture rather than about one of its own
components. Raises ordering and trust questions — which plugin's project-level rule runs first,
what happens when two disagree.

**Waits on:** a concrete case. Every example in the charter is covered by category rules plus
component-scoped plugin rules.

### Rule documentation pages

Each rule id linking to a page explaining the failure mode with a worked example — what
`shellcheck` and `ruff` both do well, and a large part of why their diagnostics are trusted.

**Waits on:** the rule set settling. Documenting eleven rules that are about to become thirty is
work done twice.

### Indexed rule dispatch

Rules currently each walk every component. If a project ever reaches thousands of components, hand
them a category index instead.

**Waits on:** evidence. Optimising a walk over tens of items is not worth the indirection.

### Cross-project validation

A platform composed of several project files, validated together. Speculative; nothing in the
roadmap needs it.

## Explicitly not planned

- **Technology-specific rules in the engine.** They belong in plugins. This is the decision the
  whole architecture rests on.
- **Rules that mutate the project.** Validation observes; recommendation proposes.
- **Making warnings fail by default.** Warnings that get read beat errors that get suppressed.
- **A second issue type for validation.** One vocabulary, shared by every layer (ADR-0008).
