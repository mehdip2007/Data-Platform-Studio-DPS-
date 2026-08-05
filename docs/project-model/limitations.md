# Project Model - Known Limitations

What the module deliberately does not do, and what it cannot do. Each entry says whether it is a
choice or a defect, because the two need different responses.

## By design

### Settings are not type-checked

`Component.settings` is opaque to the core, so mypy cannot check it and neither can the core.
A typo in `max_connectionss` is caught by the owning plugin, not by the type system.

This is the price of the plugin ecosystem
([ADR-0003](../architecture/ADR/ADR-0003-canonical-project-model.md)). It becomes much less
painful in M2, when the plugin registry implements `SettingsSchemaResolver` and can reject an
unknown key with a message. Until then, `PermissiveSettingsResolver` accepts everything.

### No per-environment component overrides

`Environment` carries a kind and variables and nothing else. There is no way to say "in
production, Postgres gets 16GB".

Deliberately absent rather than forgotten: override merge semantics - shallow or deep, whether a
plugin may veto an override, how a diff is displayed - is an architectural decision that deserves
its own ADR. Improvising it now would be the kind of shortcut that is expensive to undo.

### Version strings are not parsed

`VersionSpec` is free-form. The core does not know whether `16` is newer than `15`, because
version *semantics* differ per technology - Postgres major-only versioning and Kafka's `x.y.z` are
not the same language. Comparison belongs to the owning plugin.

### The vocabularies are closed

A plugin cannot add a `StackCategory` or a `ConnectionRole`. This is intentional: the validation,
recommendation and diagram engines all reason over these values, and an open vocabulary would mean
each of them has to handle values it has never seen. If a technology genuinely does not fit the
fourteen categories, that is a signal to discuss the vocabulary, not to extend it locally.

### Every connection implies startup ordering

`ProjectGraph` treats all connections as ordering constraints. A `MONITORS` edge arguably should
not - Prometheus does not need its subject running before it starts.

The simplification is currently harmless (monitoring edges rarely create cycles) and is recorded
rather than papered over. If it becomes a real constraint, the fix is a property of
`ConnectionRole` rather than a new field on every connection.

### Comments in project files are lost on regeneration

PyYAML's safe loader discards comments, so a hand-written comment does not survive a
load-and-save cycle. Preserving them would need a round-tripping YAML library, which adds a
dependency to a core that [ADR-0002](../architecture/ADR/ADR-0002-monorepo-and-packaging.md) keeps
deliberately thin. Revisit if users report it.

### Some control characters are rejected

Strings may not contain C0/C1 control characters or Unicode line/paragraph separators. Tab and
newline are fine.

YAML either refuses these characters or silently rewrites them as newlines, so a model holding one
could be saved and reloaded as something *different*. Rejecting them on construction is the
narrower failure. Found by the property-based round-trip test rather than by inspection.

## Current implementation limits

### Linear lookups

`Project.component(id)` scans, and `Project.graph` rebuilds on each access. Both are O(n) on a
collection that is realistically tens of items, and the alternative - a cached index on a frozen
model - risks staleness for no measured gain. If profiling ever disagrees, a cache is a local
change behind the same API.

### No project diffing yet

The model is immutable and comparable, which is the precondition, but there is no typed
`ProjectDelta`. Comparing two projects today means comparing them field by field. Version control
(M-later) and the AI advisor both need this.

### No component rename

Renaming means `without_component` then `with_component`, and re-adding the connections by hand.
A first-class rename that rewrites every reference is straightforward and not yet written.

### Error messages are English-only

Every error explains why, in English. There is no localisation seam.

## Not defects

Worth stating explicitly, because they look like gaps:

- **There is no compatibility validation.** "Kafka without consumers", "warehouse without storage",
  port conflicts - all of that is the validation engine, M3. The model provides the graph those
  rules will run over.
- **There is no persistence beyond files.** Database-backed projects arrive with the backend, M6.
- **There is no plugin loading.** M2.
- **There are no generators.** M5.
