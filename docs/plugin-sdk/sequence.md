# Plugin SDK - Sequences

## Discovery and conflict resolution

```mermaid
sequenceDiagram
    participant CLI
    participant Reg as Registry
    participant FS as FilesystemSource
    participant EP as EntryPointSource

    CLI->>Reg: load()
    Reg->>FS: discover()
    Note over FS: --plugin-path, ./plugins,<br/>~/.dps/plugins, $DPS_PLUGIN_PATH
    FS-->>Reg: DiscoveredPlugin | PluginLoadFailure ...
    Reg->>EP: discover()
    Note over EP: the dps.plugins entry-point group
    EP-->>Reg: DiscoveredPlugin | PluginLoadFailure ...

    Reg->>Reg: partition into candidates and failures
    alt strict and any failure
        Reg-->>CLI: StrictModeError
    end
    Reg->>Reg: group by name, rank by origin (stable sort)
    alt strict and a name has two sources
        Reg-->>CLI: DuplicatePluginError
    end
    Note over Reg: winner keeps its source;<br/>losers recorded in shadowed_by
    Reg->>Reg: load each settings schema
    Reg-->>CLI: resolved plugins + load_failures()
```

The sort is stable, so within one origin the source that yielded first wins. Sources yield in
search-path order, which is what makes a project-local plugin override a user-global one.

## Loading one plugin from disk

```mermaid
sequenceDiagram
    participant FS as FilesystemSource
    participant M as load_manifest
    participant Reg as Registry

    FS->>M: load_manifest(./plugins/postgres)
    M->>M: read and parse plugin.yaml
    M->>M: manifest_version == 1?
    M->>M: category is a legal StackCategory? (strict)
    M->>M: profile known? keep the raw slug either way
    M->>M: confine every path-referenced field
    M->>M: requires_dps satisfied by this DPS?
    alt any check fails
        M-->>FS: PluginSdkError
        FS->>FS: convert to PluginLoadFailure
        Note over FS: discovery continues -<br/>one broken plugin hides nothing
    end
    M-->>FS: Manifest

    Reg->>Reg: _load_schema(manifest)
    Reg->>M: resolve_path("schemas/settings.json")
    Note over M: confinement re-checked here,<br/>not trusted from parse time
    alt unreadable, not JSON, or not an object
        Reg->>Reg: PluginLoadFailure - never "no schema"
    end
```

That last branch is the one worth dwelling on. A declared-but-unreadable schema and an absent
schema are indistinguishable to every consumer, so treating the first as the second would let a
typo in a filename silently make one technology accept anything.

## Validating a component's settings

```mermaid
sequenceDiagram
    participant V as Validation engine (M3)
    participant Reg as Registry
    participant JS as jsonschema

    V->>Reg: validate_settings("postgres", component.settings)
    alt technology unknown
        Reg-->>V: one issue - "no plugin provides technology 'postgres'"
        Note over Reg: a typo must not read as "no problems"
    end
    alt plugin declares no schema
        Reg-->>V: () - nothing to say
    end
    Reg->>JS: Draft202012Validator(schema).iter_errors(settings)
    JS-->>Reg: every error, not just the first
    Reg-->>V: (SettingsIssue(path="max_connections", ...), ...)
```

## Where the core sits in all of this

```mermaid
flowchart LR
    subgraph SDK["dps-plugin-sdk"]
        R[Registry]
        M[Manifest]
    end
    subgraph Core["dps-core"]
        P1[SettingsSchemaResolver]
        P2[TechnologyCatalog]
        TP[TechnologyProfile]
    end
    V[Validation M3]
    Rec[Recommendation M4]

    M -->|projected to| TP
    R -.implements.-> P1
    R -.implements.-> P2
    V --> P1
    V --> P2
    Rec --> P2

    style Core fill:#2d6a4f,color:#fff
```

The core declares the ports; the registry fills them. `Manifest` never crosses into the core - it
is projected to `TechnologyProfile`, which carries only technology, category and profile. When the
manifest gains `health_checks` in M9, nothing in the core changes.

## What M3 will add

```mermaid
sequenceDiagram
    participant V as Validation engine (M3)
    participant Reg as Registry
    participant Mod as plugin's python_module

    V->>Reg: rules_for("postgres")
    Reg->>Mod: import python_module
    Reg->>Mod: getattr(module, RULES_FACTORY)()
    Mod-->>Reg: PluginRules
    Reg->>Reg: isinstance check against the Protocol
    V->>Mod: rules.validate(component)
    Mod-->>V: (SettingsIssue, ...)
```

The Protocol and the `RULES_FACTORY` name exist today so plugin authors can code against them; the
loading is M3's. The manifest slot is already in v1, so nothing needs a version bump.
