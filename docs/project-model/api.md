# Project Model - API Reference

Everything here is importable from `dps.core.model` or `dps.core.serialization`. The individual
modules are an implementation detail; these two package boundaries are the API.

## `Project`

The aggregate root. Frozen.

| Field | Type | Default | Notes |
|---|---|---|---|
| `schema_version` | `int` | `SCHEMA_VERSION` (1) | Document format version |
| `name` | `Slug` | required | Machine name; artifact root |
| `display_name` | `str` | `""` | Falls back to `name` via `.label` |
| `description` | `str` | `""` | |
| `version` | `str` | `"0.1.0"` | The user's version, not the schema's |
| `components` | `tuple[Component, ...]` | `()` | |
| `connections` | `tuple[Connection, ...]` | `()` | |
| `environments` | `tuple[Environment, ...]` | `()` | |
| `metadata` | `Mapping[str, JsonData]` | `{}` | Uninterpreted |

### Queries

| Method | Returns | Raises |
|---|---|---|
| `.label` | `str` | |
| `.component_ids` | `tuple[ComponentId, ...]` | |
| `.graph` | `ProjectGraph` | freshly derived each access |
| `.has_component(id)` | `bool` | |
| `.component(id)` | `Component` | `ComponentNotFoundError` |
| `.components_in(category)` | `tuple[Component, ...]` | |
| `.connections_from(id)` | `tuple[Connection, ...]` | edges where `id` is the user |
| `.connections_to(id)` | `tuple[Connection, ...]` | edges where `id` is used |
| `.environment(name)` | `Environment` | `KeyError` |

### Derivations

Each returns a **new** `Project` and re-runs every invariant. The receiver is never modified.

| Method | Notes |
|---|---|
| `.with_component(component)` | Appends. Duplicate id fails validation. |
| `.with_updated_component(component)` | Replaces by id. `ComponentNotFoundError` if absent. |
| `.without_component(id)` | Also drops every connection touching it. |
| `.with_connection(connection)` | Unknown endpoint or duplicate edge fails validation. |
| `.without_connection(connection)` | Matches on `(source, target, role)`. No-op if absent. |
| `.with_environment(environment)` | Duplicate name fails validation. |
| `.without_environment(name)` | No-op if absent. |

### Invariants

Enforced on construction and on every derivation:

- Component ids are unique.
- Every connection endpoint resolves to a component in the same project.
- `(source, target, role)` is unique - two roles between the same pair are fine, the same role
  twice is not.
- Environment names are unique.
- `schema_version` matches this build.

## `Component`

| Field | Type | Default |
|---|---|---|
| `id` | `ComponentId` | required |
| `technology` | `Slug` | required |
| `category` | `StackCategory` | required |
| `version` | `VersionSpec \| None` | `None` |
| `display_name` | `str` | `""` |
| `description` | `str` | `""` |
| `settings` | `Mapping[str, JsonData]` | `{}` |
| `resources` | `ResourceRequest` | `ResourceRequest()` |
| `volumes` | `tuple[Volume, ...]` | `()` |
| `ports` | `tuple[PortBinding, ...]` | `()` |
| `secrets` | `tuple[SecretRef, ...]` | `()` |
| `tags` | `tuple[Slug, ...]` | `()` |

`.label` returns `display_name` or the id. Volume names, port names and secret keys must each be
unique within the component.

## `Connection`

`source` **uses** `target`. Reading direction is fixed: startup ordering brings targets up first,
and diagrams draw the arrow from user to used.

| Field | Type |
|---|---|
| `source` | `ComponentId` |
| `target` | `ComponentId` |
| `role` | `ConnectionRole` |
| `description` | `str` |

`.key` is `(source, target, role)`. A component cannot connect to itself.

## Supporting types

**`ResourceRequest`** - `cpu: float | None`, `memory_mb: int | None`, `replicas: int = 1`.
`None` means unspecified, which is different from zero: the generator omits the constraint.

**`Volume`** - `name: Slug`, `mount_path: str`, `size_gb: int | None`, `persistent: bool = True`.

**`PortBinding`** - `name: Slug`, `container_port: int` (1-65535), `host_port: int | None`,
`protocol: "tcp" | "udp"`, `exposure: ExposureKind`.

**`SecretRef`** - `key: SecretKey` (env-var shaped), `description: str`,
`provider_hint: str | None`, `required: bool = True`. **No value field, by design.**

**`Environment`** - `name: Slug`, `kind: EnvironmentKind`, `description: str`,
`variables: Mapping[str, JsonData]`.

## `ProjectGraph`

Derived from a project; never constructed directly in normal use.

| Method | Returns |
|---|---|
| `.node_ids` | `tuple[ComponentId, ...]` in project order |
| `.dependencies_of(id)` | components this one uses, sorted |
| `.dependents_of(id)` | components that use this one, sorted |
| `.is_isolated(id)` | `bool` - no edges in either direction |
| `.topological_order()` | startup order; raises `CyclicDependencyError` |
| `.has_cycle()` | `bool` - the non-raising counterpart |

## Enums

**`StackCategory`** - `infrastructure`, `storage`, `streaming`, `processing`, `transformation`,
`scheduling`, `warehouse`, `lakehouse`, `visualization`, `monitoring`, `observability`,
`security`, `machine-learning`

**`ConnectionRole`** - `reads-from`, `writes-to`, `queries`, `orchestrates`, `monitors`,
`authenticates-with`, `depends-on`

**`ExposureKind`** - `internal`, `cluster`, `public`

**`EnvironmentKind`** - `local`, `development`, `staging`, `production`

These vocabularies are closed. Plugins choose from them; they do not extend them, because the
validation, recommendation and diagram engines all reason over these values.

## Primitives

| Name | Meaning |
|---|---|
| `Slug` | `^[a-z][a-z0-9-]{0,62}$` - valid as a DNS label, Compose service, K8s name and YAML key |
| `ComponentId` | A slug used as a component's primary key |
| `SecretKey` | `^[A-Z][A-Z0-9_]{0,62}$` - environment-variable shaped |
| `VersionSpec` | Free-form, 1-64 chars. The core does not parse it; the plugin does |
| `JsonData` | JSON data as a caller writes it - plain `list` and `dict` allowed |
| `JsonValue` | JSON data as the model stores it - `tuple` and `ImmutableMapping` |
| `SettingsMapping` | The annotation for open-ended fields: accepts any mapping, stores frozen |
| `ImmutableMapping` | Hashable read-only mapping |
| `check_text(s)` | Rejects characters a project file cannot carry unchanged |

## Serialization

```python
from dps.core.serialization import (
    load_project,  # Path -> Project
    load_project_text,  # str (YAML or JSON) -> Project
    dump_project,  # Project -> canonical YAML
    dump_project_json,  # Project -> JSON (indent=0 for compact)
    save_project,  # writes YAML, or JSON for a .json extension
    project_to_document,  # Project -> plain dict
    project_from_document,
    migrate,  # upgrade a document to the current schema_version
    register_migration,  # decorator, keyed by the version it reads
    project_json_schema,  # the generated JSON Schema
    write_json_schema,  # returns True if the file changed
)
```

## Errors

```
DpsError
├── ProjectModelError (also ValueError -> wrapped by Pydantic)
│   ├── DuplicateComponentIdError
│   ├── DuplicateConnectionError
│   ├── DuplicateNameError
│   ├── DuplicateEnvironmentError
│   ├── UnknownComponentReferenceError
│   ├── SelfConnectionError
│   └── CyclicDependencyError
├── ComponentNotFoundError (also LookupError)
└── SerializationError
    ├── UnsupportedSchemaVersionError
    └── ProjectDecodeError
```

Anything raised inside a validator surfaces as a `pydantic.ValidationError` with the explanatory
message intact. `UnsupportedSchemaVersionError` is the deliberate exception and propagates as
itself.
