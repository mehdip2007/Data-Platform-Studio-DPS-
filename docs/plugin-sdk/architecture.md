# Plugin SDK - Architecture

## Position in the system

```
                dps-cli
                   |
                   v
            dps-plugin-sdk  ------ implements ------>  ports declared by
          (manifest, sources,                            dps-core
           registry, rules)                     (SettingsSchemaResolver,
                   |                              TechnologyCatalog)
                   v
                dps-core
```

The SDK depends on the core. The core does not depend on the SDK, and never will: it declares the
Protocols it needs and the registry satisfies them structurally (ADR-0001). `jsonschema` and
`packaging` live here rather than in the core, keeping the innermost layer at `pydantic` + `pyyaml`
(ADR-0002).

## Module layout

```
dps-plugin-sdk/src/dps/plugin_sdk/
├── errors.py        the SDK error hierarchy, each error explaining *why*
├── manifest.py      plugin.yaml parsing, validation, and path confinement
├── sources.py       PluginOrigin, DiscoveredPlugin, PluginLoadFailure, the two sources
├── registry.py      conflict resolution and the two core-port implementations
└── rules.py         the capability-module contract, reserved for M3
```

## The three types that carry discovery

```python
DiscoveryItem = DiscoveredPlugin | PluginLoadFailure
```

A source yields one or the other for everything it finds. This small union is doing real work: the
previous design skipped anything that failed to load, which meant a plugin rejected for a security
violation vanished with no diagnostic. Making failure a *value* rather than a `continue` is what
lets the registry collect it and the CLI report it.

`PluginOrigin` is an enum rather than a string because the registry ranks origins to resolve
conflicts, and a magic string compared with `!=` is precisely how that ranking silently inverted
in the first implementation.

## Conflict resolution

```python
ordered = sorted(group, key=lambda d: _ORIGIN_RANK[d.origin])
```

One line, and the reasoning behind it matters. Python's sort is **stable**, so equal origins keep
the order their source yielded them in. Sources yield in precedence order - `--plugin-path`, then
`./plugins`, then `~/.dps/plugins`, then `$DPS_PLUGIN_PATH` - so "first wins" means "earlier search
path wins", and a project-local checkout overrides a user-global install.

Sorting by anything else, such as the source label, would make precedence depend on where the
directories happen to sit in the alphabet. That is not a hypothetical: it is what the first
implementation did, and it made `~/.dps/plugins` beat `./plugins` on a typical machine - backwards
from the reason filesystem discovery exists at all.

Losers are recorded in `shadowed_by`. Shadowing is resolvable but never silent.

## Path confinement, checked twice

Every path-referenced manifest field must resolve inside the plugin directory. `settings_schema:
../../../etc/passwd` is a read primitive today, and once templates are rendered by path it is
arbitrary file contents flowing into generated output.

The check happens in two places on purpose:

1. `load_manifest` confines every path so a bad plugin fails fast at discovery.
2. `Manifest.resolve_path` confines again, every time a path is turned into something readable.

The second is not redundant. Parse-time-only checking leaves a window in which a symlink swapped
after discovery escapes the directory - which the earlier implementation demonstrably allowed. The
manifest therefore stores the raw strings, because they are the on-disk contract, and hands out
resolved paths only through the confining accessor. Callers must not join paths themselves.

## Strict vs. reported

Two modes, one rule: an interactive user wants to get work done; CI wants determinism.

| | default | `--strict-plugins` |
|---|---|---|
| Name conflict | resolve, record `shadowed_by` | `DuplicatePluginError` |
| Load failure | collect, report on stderr | `StrictModeError` |
| Unknown `profile` | warn, treat as no hint | warn, treat as no hint |

`dps plugins lint` reports everything and exits non-zero, for the case where you want the report
without changing how discovery behaves.

## Why the registry does not inherit its ports

`Registry` implements `SettingsSchemaResolver` and `TechnologyCatalog` without subclassing either.
That is what structural typing is for: an implementation should not have to inherit anything to
qualify, and `isinstance` still works because both Protocols are `@runtime_checkable`. Inheriting
would have made the ports nominal, which defeats the point of declaring them as Protocols.

`PluginSource` follows the same pattern, for consistency with the two seams the core declares.

## Hermetic discovery

`FilesystemSource(paths, use_defaults=False)` scans only what it is given - no current directory,
no home directory, no environment variable. `main()` accepts an injected `Registry`.

Both exist for testability, and they are not a nicety. With the defaults always included, a
discovery test consults the developer's home directory and the distributions installed on the
machine, so it passes or fails for reasons unrelated to the code. The CLI test asserting "no
plugins discovered" previously passed only because nobody had installed one.
