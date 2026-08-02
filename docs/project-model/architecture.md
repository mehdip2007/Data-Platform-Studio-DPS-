# Project Model - Architecture

## Position in the system

`dps-core` is the innermost layer. It depends on Pydantic and PyYAML and on nothing else inside
DPS ([ADR-0001](../architecture/ADR/ADR-0001-clean-architecture.md)). Everything else depends on
it.

```
     backend/          frontend/          plugins/
         |                 |                  |
         +--------- depends on ---------------+
                           |
                           v
                       dps.core
                    (project model)
```

## Module layout

Files are kept small so that each has one reason to change.

```
core/src/dps/core/
├── errors.py                     every DPS error, each explaining *why*
├── model/
│   ├── base.py                   DpsModel: frozen, strict, text-safe
│   ├── primitives.py             ids, slugs, ImmutableMapping, JSON types
│   ├── enums.py                  the closed vocabularies
│   ├── resources.py              ResourceRequest, Volume, PortBinding
│   ├── secrets.py                SecretRef
│   ├── component.py              Component
│   ├── connection.py             Connection
│   ├── environment.py            Environment
│   ├── project.py                Project - the aggregate root
│   └── graph.py                  ProjectGraph - derived topology
├── ports/
│   └── settings_schema.py        the plugin seam (implemented in M2)
└── serialization/
    ├── codec.py                  YAML/JSON read and write
    ├── schema.py                 JSON Schema generation
    └── migrations.py             schema_version upgrade chain
```

Import from `dps.core.model` and `dps.core.serialization`, not from the individual modules. The
split exists to keep files reviewable; the package boundaries are the API.

## The two-layer typing scheme

This is the module's central design decision and the reason it looks the way it does.

**Layer A is the structure**, and it is statically typed:

```python
Component(
    id="postgres",  # ComponentId - constrained slug
    technology="postgres",  # Slug - a plugin id, uninterpreted
    category=StackCategory.STORAGE,  # closed enum
    resources=ResourceRequest(cpu=2),  # typed
    ports=(PortBinding(name="sql", container_port=5432),),
)
```

Nothing here names a technology. `technology="postgres"` is a *reference* to a plugin, not
knowledge about Postgres.

**Layer B is the technology's own configuration**, and the core does not read it:

```python
settings = {"max_connections": 200, "shared_buffers": "256MB"}
```

The core carries it, freezes it, serializes it, and never interprets it. Its schema belongs to the
plugin that owns `technology`.

The seam between the layers is a port:

```python
class SettingsSchemaResolver(Protocol):
    def schema_for(self, technology: str) -> Mapping[str, Any] | None: ...
    def validate_settings(
        self, technology: str, settings: Mapping[str, Any]
    ) -> tuple[SettingsIssue, ...]: ...
```

The core declares it; M2's plugin registry implements it. Until then
`PermissiveSettingsResolver` is the default - a real implementation that accepts everything, so
call sites can always depend on the port being present rather than checking for `None`.

## How immutability actually holds

Pydantic's `frozen=True` blocks attribute assignment. It does not freeze containers - a `dict`
field on a frozen model is still mutable in place. The module closes that hole in three ways:

1. Every collection field is a `tuple`, not a `list`.
2. Open-ended data uses `ImmutableMapping`, a hashable read-only mapping that freezes recursively:
   nested dicts become `ImmutableMapping`, nested lists become tuples.
3. `SettingsMapping` is annotated as `Mapping[str, JsonData]` rather than as `ImmutableMapping`,
   so callers can pass a plain `dict` - which is what anyone writing `settings={...}` will do -
   while the stored value is always frozen. `Mapping` has no mutating methods, so the read side
   stays honest.

The result is that models are genuine value objects: comparable, hashable, safe to share.

## How derivation works

Every `with_*` method routes through one private helper:

```python
def _derive(self, **updates: object) -> Self:
    return type(self).model_validate(dict(self) | updates)
```

`model_copy(update=...)` deliberately skips validation, which is exactly wrong for a model whose
invariants span fields - it would happily produce a project with a dangling connection. Going
through `model_validate` means a derived project is held to the same standard as a constructed
one, including cross-field checks.

`without_component` is the one that shows why this matters: it removes the component *and* every
connection touching it, atomically, because a project with an unresolvable reference is not a
valid project.

## Why the graph lives in the model

`ProjectGraph` is the only place in the model layer that runs an algorithm. It is here rather than
in the validation engine (M3) because reachability and startup order are *structural facts* that
follow from the shape of the graph alone. "Kafka has no consumers" is a compatibility rule and
belongs to the validator; "nothing can start first" is a property of the graph.

Ties in the topological sort break alphabetically, which makes the order - and therefore every
artifact generated from it - byte-stable across runs and machines.

The graph is derived on each access rather than cached, so it can never disagree with the project
it describes. Two representations of one fact is how they diverge.

## Error design

Errors carry structured attributes alongside a message that explains *why*, because the charter
requires the validator to teach rather than merely reject. Two inheritance details are load-bearing:

- Errors raised inside Pydantic validators inherit `ValueError`, because Pydantic only wraps
  `ValueError` into a `ValidationError`. Constructing a `Project` with a duplicate id therefore
  raises `ValidationError` with the explanatory message intact.
- `UnsupportedSchemaVersionError` deliberately does *not* inherit `ValueError`, so it propagates
  as itself. It is a statement about the file format rather than about the architecture, and
  callers handle it differently.
