# Plugin SDK - API Reference

Everything here is importable from `dps.plugin_sdk`.

## The manifest: `plugin.yaml`

The authors' contract. Version 1.

| Field | Type | Required | Notes |
|---|---|---|---|
| `name` | string | yes | The plugin id, and the value `Component.technology` carries. Unique across the registry. |
| `version` | string | yes | The plugin's own version. Not interpreted. |
| `manifest_version` | integer | yes | Currently `1`. |
| `category` | string | yes | A `StackCategory` value. **Strict** - unknown values are refused. |
| `profile` | string | no | A `DeploymentProfile` value. **Open** - unknown values warn and mean no hint. |
| `requires_dps` | string | no | PEP 440 specifier, e.g. `">=0.4"` or `">=0.4,<1.0"`. Enforced at load. |
| `settings_schema` | string or mapping | no | Path to a `.json` file, or an inline JSON Schema. |
| `python_module` | string | no | Dotted path to a capability module. **Reserved** - loaded in M3. |
| `templates` | mapping | no | Target name to template path. **Reserved** - consumed in M5. |

Path-referenced fields (`settings_schema`, every `templates` value) must be relative and resolve
inside the plugin directory. Absolute paths, `..` that escapes, and symlinks pointing outside are
all refused.

### Strict `category`, open `profile`

The rule behind the difference: **strict where a missing value has no safe fallback, lenient where
it does.**

A component whose category DPS does not recognise has no valid representation - dropping it
corrupts the model, coercing it lies - so an unknown category is refused and `requires_dps` is the
correct way to say "this plugin needs a newer DPS". An unknown *profile* has an obvious fallback:
no hint, which is what an absent profile already means. It is kept as `profile_raw`, reported by
`dps plugins lint`, and ignored by the recommendation engine.

## `Manifest`

Frozen dataclass. The SDK's in-memory manifest; the core never sees one.

| Attribute | Type |
|---|---|
| `name`, `version` | `str` |
| `manifest_version` | `int` |
| `category` | `StackCategory` |
| `plugin_dir` | `Path` |
| `profile` | `DeploymentProfile \| None` |
| `profile_raw` | `str \| None` - the slug as written, even when unrecognised |
| `requires_dps` | `str \| None` |
| `settings_schema_path` | `str \| None` - as written; resolve with `resolve_path` |
| `settings_schema_inline` | `Mapping[str, object] \| None` |
| `python_module` | `str \| None` |
| `templates` | `Mapping[str, str]` |

| Member | Returns |
|---|---|
| `.has_settings_schema` | whether a schema is declared at all |
| `.has_unknown_profile` | `profile` was written but is not a known member |
| `.resolve_path(raw, field_name)` | confined absolute `Path`; raises `ManifestPathEscapeError` |

`load_manifest(plugin_dir) -> Manifest` parses and validates. Never join a manifest path yourself -
`resolve_path` is the only supported way, because it re-checks confinement at the point of use.

## Discovery

```python
DiscoveryItem = DiscoveredPlugin | PluginLoadFailure
```

**`PluginOrigin`** - `FILESYSTEM` (`"filesystem"`) or `ENTRY_POINT` (`"entrypoint"`).

**`DiscoveredPlugin`** - `manifest`, `source` (a diagnostic label), `origin`.

**`PluginLoadFailure`** - `source`, `origin`, `reason`, `plugin_dir`. Yielded in place of a plugin
that could not be loaded, so discovery continues without the breakage vanishing.

**`PluginSource`** - a `@runtime_checkable` Protocol:

```python
def discover(self) -> Iterator[DiscoveryItem]: ...
```

Yield in precedence order: earlier beats later.

**`FilesystemSource(paths=None, *, use_defaults=True)`**

`search_dirs()` returns, in order: `paths`, then `./plugins`, `~/.dps/plugins`, and
`$DPS_PLUGIN_PATH` (split on `os.pathsep`). `use_defaults=False` scans only `paths` - required for
any hermetic caller, tests included.

**`EntryPointSource()`**

Reads the `dps.plugins` group. An entry point may resolve to a callable returning the plugin
directory (the conventional shape), a `Path`, a string, or a module whose `__file__` sits in the
plugin directory.

```toml
[project.entry-points."dps.plugins"]
postgres = "dps_plugin_postgres:plugin_dir"
```

## `Registry`

```python
Registry(sources=None, strict=False)
```

`sources` defaults to `[FilesystemSource(), EntryPointSource()]`. Pass an explicit list for
hermetic behaviour.

| Method | Returns |
|---|---|
| `.load()` | discover and resolve. Idempotent. |
| `.reload()` | discard and discover again |
| `.plugins()` | every resolved plugin, sorted by name |
| `.get(name)` | one plugin, or `None` |
| `.load_failures()` | everything found but not loadable |
| `len()`, `in`, iteration | over resolved plugins |

**`RegisteredPlugin`** - `manifest`, `source`, `origin`, `shadowed_by`, `warnings`.

### Ports it satisfies

```python
schema_for(technology) -> Mapping[str, object] | None
validate_settings(technology, settings) -> tuple[SettingsIssue, ...]
profile_for(technology) -> TechnologyProfile | None
```

`validate_settings` reports *every* issue, not just the first, so a form can be fixed in one pass.
An unknown technology returns an issue rather than an empty tuple - the usual cause is a typo in
`Component.technology`, and "no problems" is the least useful possible answer to a technology
nothing knows about. Issue paths are dotted (`buckets.1`), matching a form field rather than a
JSON Pointer.

## Capability modules (reserved for M3)

```python
@runtime_checkable
class PluginRules(Protocol):
    def validate(self, component: Component) -> tuple[SettingsIssue, ...]: ...


RULES_FACTORY = "get_rules"
```

A module named by `python_module` must expose `get_rules() -> PluginRules`. A factory rather than
a module-level instance, so construction is lazy and the SDK can pass context later without
breaking the signature authors code against today. The SDK ships the *name*, not a stub
implementation - the function belongs in the plugin.

Validation only. Lifecycle hooks are deliberately excluded (ADR-0006): designing `before_generate`
before a generator exists would mean M5 inheriting a wrong abstraction.

## Errors

```
PluginSdkError
├── InvalidManifestError (also ValueError)
│   ├── UnknownCategoryError
│   └── ManifestPathEscapeError
├── InvalidSettingsSchemaError
├── IncompatiblePluginError      requires_dps not satisfied
├── StrictModeError              a load failure, made fatal by --strict-plugins
└── DuplicatePluginError         a name conflict, in strict mode
```

Sources catch `PluginSdkError` from `load_manifest` and convert it to a `PluginLoadFailure`, so one
broken plugin never aborts discovery of the rest.
