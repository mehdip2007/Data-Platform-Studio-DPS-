# ADR-0003: The Canonical Project Model

## Status

Accepted (2026-08-02, M1).

## Context

Every DPS subsystem reads from one model: validation, recommendation, artifact generation,
deployment, documentation, and both the Wizard and the Canvas. It is the single decision in the
product that is genuinely expensive to change later, because every subsequent milestone binds to
it.

Four questions had to be answered before any of it could be written.

1. **How strongly typed can it be?** The charter asks for a strongly typed model *and* for a core
   that contains no technology-specific logic. For per-technology configuration - Postgres
   `max_connections`, Kafka `partitions` - those two requirements point in opposite directions.
2. **Mutable or immutable?** The recommendation engine, the AI advisor and two UIs all "edit" a
   project, often speculatively.
3. **How do components identify and reference each other?**
4. **Where does derived information live?**

## Decision

### Two-layer typing

**Layer A - structure - is statically typed and lives in the core.** Project identity,
environments, components, stack categories, connections and their roles, exposure, resources,
volumes and secret references. Fully Pydantic-typed. This layer never names a technology.

**Layer B - technology settings - is dynamically validated at the plugin boundary.**
`Component.settings` is an immutable string-keyed mapping of JSON data, opaque to the core. Its
schema belongs to the plugin that owns `Component.technology`.

The core declares the port it needs - `dps.core.ports.settings_schema.SettingsSchemaResolver` -
and ships `PermissiveSettingsResolver` as the default until M2 supplies a real registry. The core
never imports a plugin.

### Immutability, structurally

`DpsModel` sets `frozen=True` and `extra="forbid"`. Because Pydantic's `frozen` does not freeze
the containers held in fields, every collection field is a `tuple`, and open-ended data uses a
hashable `ImmutableMapping` that freezes recursively. Models are genuine value objects.

Change happens by **derivation**: `Project.with_component`, `.without_component`,
`.with_connection` and friends return a new project and re-run every invariant.

### Identity by slug, references by id

`ComponentId` is a slug matching `^[a-z][a-z0-9-]{0,62}$` - simultaneously valid as a DNS label, a
Compose service name, a Kubernetes object name and a YAML key, so it can be used verbatim in
generated artifacts. Components reference each other only by id, so the model stays a flat,
serializable document with no reference cycles.

### Derived information is derived, never stored

`Project.graph` builds a fresh `ProjectGraph` on each access. Adjacency, startup order and cycle
detection are computed, so they cannot disagree with the project they describe.

### Text the format cannot carry is rejected on construction

Strings containing C0/C1 control characters or Unicode line/paragraph separators are rejected by
every model field and by `freeze`. YAML either refuses them or silently rewrites them as newlines,
so a model holding one could be saved and reloaded as something different. Tab and newline are
allowed. This was found by the property-based round-trip test, not by inspection.

## Alternatives considered

**A discriminated union of concrete component types** (`PostgresComponent`, `KafkaComponent`, ...)
in the core. Full static typing, excellent editor support, and it makes "add a technology" mean
"edit the core" - exactly what [ADR-0001](ADR-0001-clean-architecture.md) forbids and what would
prevent third-party plugins from existing. Rejected.

**Plugins registering Pydantic models that the core resolves at runtime.** Preserves typing at the
plugin boundary, but the core would have to import plugin-provided classes to build the union, and
the resulting model would not be serializable without also serializing which plugin version
produced it. Deferred: a plugin can still validate settings against its own Pydantic model behind
the `SettingsSchemaResolver` port, which gets most of the benefit with none of the coupling.

**A mutable model with explicit undo.** Familiar and cheaper for a canvas UI. Rejected: every
consumer would then need defensive copies, "the AI edits the model" becomes an aliasing hazard,
and architecture diffing - a stated product goal - becomes bookkeeping rather than a comparison of
two values.

**UUID component identifiers.** Stable under rename, which is a real benefit. Rejected because ids
appear in generated artifacts and in the project file: `postgres` in a Compose service name and a
Git diff is worth far more than rename-stability, which is rare and can be handled by a rename
operation that rewrites references.

**Storing the topology alongside the components.** Faster. Rejected: two representations of one
fact is how they diverge.

## Consequences

- Adding a technology touches no core code. The property the product depends on holds.
- `Component.settings` cannot be checked by mypy. Users get validation from the plugin, not from
  the type checker. This is the price of the plugin ecosystem and is paid knowingly.
- Speculative edits are free and safe: derive a project, inspect it, discard it. This is what makes
  the recommendation engine and the AI advisor tractable, and what makes architecture diffing a
  comparison of two immutable values.
- `Project.component()` is a linear scan and `Project.graph` is rebuilt on each access. Both are
  O(n) on a collection that is realistically tens of items. If profiling ever says otherwise, a
  cache is a local change behind the same API.
- The core has 100% test coverage and no external dependencies beyond Pydantic and PyYAML.

## Future considerations

- **Per-environment component overrides.** Deliberately absent from `Environment`. Merge semantics
  - shallow or deep, whether a plugin may veto an override, how a diff is displayed - is its own
  architectural decision and deserves its own ADR.
- **Project diffing.** The model is immutable and comparable, which is the precondition; a typed
  diff (`ProjectDelta`) is the natural next step and is needed by version control and by the AI
  advisor, which should propose a patch rather than a whole project.
- **Ordering semantics per connection role.** Today every connection implies startup ordering. A
  monitoring edge arguably does not. If this becomes a real constraint, the fix is a property of
  `ConnectionRole` rather than a new field on every connection.
- **Component id rename.** Should be a first-class operation that rewrites every reference, rather
  than remove-and-re-add.
