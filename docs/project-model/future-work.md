# Project Model - Future Work

Ordered by what unblocks the most downstream work. Each entry says what it is waiting on, because
several of these are cheap to write and expensive to write *early*.

## Next milestone (M2 - Plugin SDK)

### Implement `SettingsSchemaResolver`

The port exists and `PermissiveSettingsResolver` fills it. M2 replaces that with a real registry
that discovers plugins through entry points, resolves `Component.technology` to a plugin, and
validates settings against the plugin's own schema.

This is the single change that most improves the model's usefulness: today a typo in a settings
key is silently accepted.

**Waiting on:** nothing. This is the next milestone.

### Decide how a plugin declares a settings schema

JSON Schema is the obvious answer for interoperability - it is what the editor integration and the
frontend form generator both want. A plugin-supplied Pydantic model behind the port would give
better Python ergonomics. These are not exclusive; a plugin could declare a Pydantic model and the
registry could derive JSON Schema from it.

**Needs an ADR.** It determines what writing a plugin feels like.

## Soon after

### Typed project diffing

A `ProjectDelta` describing what changed between two projects: components added, removed, or
modified; connections added or removed; settings changed per key.

The model being immutable and comparable is the precondition, and it holds. This unblocks:

- version control and architecture-diff visualisation (a stated product goal)
- the AI advisor, which should propose a *patch* rather than a whole project, so a user can review
  one change at a time
- incremental deployment, which needs to know what actually changed

**Waiting on:** a concrete consumer. Writing it before either the recommendation engine or version
control exists risks guessing the shape wrong.

### Per-environment component overrides

The most-requested thing `Environment` does not do. The hard part is not the data structure, it is
the semantics:

- Shallow or deep merge for `settings`?
- May a plugin veto an override, e.g. "replicas cannot be changed per environment"?
- Are overrides validated against the plugin schema individually, or only after merging?
- How is an override displayed in a diff so it is obvious what the effective value is?

**Needs an ADR.** Deliberately deferred from M1 for exactly this reason.

### First-class component rename

Rewrites every connection and every reference atomically. Small, obvious, and worth doing before
users build habits around remove-and-re-add.

**Waiting on:** nothing. Good candidate to bundle with M2.

## Later

### Ordering semantics per connection role

Today every connection implies startup ordering. If `MONITORS` edges start creating spurious
ordering constraints, make it a property of `ConnectionRole` rather than a field on every
connection - roles are a closed vocabulary precisely so that facts like this can live on them.

**Waiting on:** evidence from real projects that this matters.

### Reverse engineering entry point

The charter asks for DPS to eventually read an existing `docker-compose.yml`, Helm chart or dbt
project and reconstruct the architecture. That is M11, but the shape is already clear: a reverse
engineer is a *producer* of `Project` values, exactly as a generator is a consumer.

No interface should be written for it yet - a port with no implementation and no near-term
consumer is speculation, and ADR-0001 is explicit that ports need a concrete consumer to justify
them. The thing that makes it possible is that `Project` is constructible from plain data, which
it already is.

### Publishing `dps-core` and the JSON Schema

Plugin authors will need to depend on `dps-core` from PyPI, and editors will want to fetch the
schema from its `$id` URL rather than from a checkout.

**Waiting on:** the model being stable enough that a plugin author's code will not break. Realistically
after M2 has exercised it.

### Localised error messages

Every error explains why, in English, with no localisation seam. Adding one means separating the
message template from the structured attributes - which the errors already carry, so the
groundwork is done.

**Waiting on:** an actual need. Not before there are users who need it.

## Explicitly not planned

- **Making settings statically typed in the core.** This would mean the core knowing about
  technologies, which is the one thing the architecture exists to prevent.
- **A mutable project model.** Immutability is what makes diffing, undo and speculative AI edits
  tractable.
- **Multi-project files.** One project, one file, one review.
- **Storing the derived graph.** Two representations of one fact is how they diverge.
