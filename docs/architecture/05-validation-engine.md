# Validation Engine

**Status: implemented (M3).** Full module documentation lives in
[docs/validation/](../validation/overview.md); the decisions behind it are recorded in
[ADR-0008](ADR/ADR-0008-validation-engine.md) and
[ADR-0009](ADR/ADR-0009-capability-module-contract.md).

## Role in the system

The Canonical Project Model guarantees a project is *structurally* valid: no duplicate ids, no
dangling connections, no self-edges. The validation engine answers the question the model cannot —
whether the architecture makes sense.

```
Project Model -> Validation -> Recommendation -> Artifact Generator -> Deployment
                     ^
                     +-- reads the model; never changes it
```

Validation observes. Proposing a change is the recommendation engine's job (M4), which is why
`dps validate --fix` does not exist.

## The standard

The charter is specific: **the validator must explain WHY something is invalid**, not merely that
it is. Every finding is an `Issue` carrying three separate things —

- `message`: what is wrong, and why it matters
- `remedy`: what to do about it
- `rule`: a stable id, so it can be filtered, counted and documented without matching on prose

— because a UI renders them differently and a terse mode drops the last.

## Where it lives

`dps-validation`, a package depending on `dps-core` and **not** on the plugin SDK. Settings
schemas and plugin-contributed rules arrive through three ports the core declares and the plugin
registry implements. That constraint is what makes those ports load-bearing rather than
ceremonial.

## The load-bearing insight

Most rules that look technology-specific are not. "Kafka without consumers" — the charter's
headline example — is really *a streaming component with no inbound reader*, equally true of
Kinesis and Pulsar. Keyed on `StackCategory`, it works before any plugin exists.

What remains genuinely technology-specific lives in the plugin that owns the technology and reaches
the engine through `ComponentRuleProvider`. There is no `rules/postgres.py`, and there will not be:
that would put technology names inside the layer [ADR-0001](ADR/ADR-0001-clean-architecture.md)
keeps free of them.

## Severity

Errors mean DPS cannot honestly generate a working platform — cycles, host-port conflicts, unknown
technologies, invalid settings. Everything else is a warning, because an architecture mid-design is
legitimately incomplete and an engine that errors on every unfinished edge is one people learn to
route around.
