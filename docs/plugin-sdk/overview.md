# Plugin SDK - Overview

Every technology DPS supports is a plugin. Adding Postgres means writing a Postgres plugin; it
never means editing the core. The Plugin SDK is what makes that true: it defines what a plugin is,
finds them, and answers the questions the core asks about a technology without the core ever
importing one.

## A plugin is a directory

That is the whole definition (ADR-0006). No Python package, no entry point, no installation step.

```
postgres/
├── plugin.yaml            the manifest - the only required file
└── schemas/
    └── settings.json      JSON Schema for this technology's settings
```

```yaml
name: postgres
version: "0.1.0"
manifest_version: 1
category: storage
profile: oltp
requires_dps: ">=0.2"
settings_schema: schemas/settings.json
```

Drop that directory into `./plugins/` or `~/.dps/plugins/`:

```bash
uv run dps plugins list
```

A complete, working example is committed at [`plugins/postgres/`](../../plugins/postgres/) and is
exercised by the integration suite, so it cannot drift from the code.

## Two locations, one model

DPS finds plugins two ways, and both yield the same thing:

| | |
|---|---|
| **Filesystem** | `--plugin-path`, then `./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH` |
| **Entry point** | the `dps.plugins` group of any installed distribution |

An entry point is a *distribution mechanism*, not a second kind of plugin. `pip install
dps-plugin-postgres` installs a wheel whose payload is the same directory shape. Authors write one
thing; wrapping it for PyPI is a six-line `pyproject.toml`.

## What a plugin owns, and what the core owns

The split is the reason the architecture holds:

**The core owns the structure.** A component's id, category, resources, ports, volumes and secret
references are typed in `dps-core` and mean the same thing for every technology.

**The plugin owns its settings.** `max_connections` and `wal_level` are opaque to the core. It
carries them, freezes them, serializes them, and never reads them. Their schema belongs here.

The core asks two questions, through two ports it declares and the registry fills:

```python
schema_for(technology)  # SettingsSchemaResolver
validate_settings(technology, settings)
profile_for(technology)  # TechnologyCatalog -> TechnologyProfile
```

`TechnologyProfile` is a deliberately narrow projection - technology, category, profile. The core
never sees a `Manifest`, and so never learns what a template or a settings schema is.

## Five things worth knowing

**Nothing fails silently.** A broken manifest, an unimportable entry point, a schema file with a
typo in its name - each becomes a reported `PluginLoadFailure`, never a skipped plugin. Discovery
continues past the broken one; the breakage does not disappear.

**A declared-but-unreadable schema is an error, not an absent schema.** Otherwise a typo in a
filename would silently make one technology accept anything.

**Conflicts resolve loudly.** Filesystem beats entry point, and an earlier search path beats a
later one, so a locally checked-out plugin overrides an installed one. The shadowing is recorded
on the winner and shown by `dps plugins list`. `--strict-plugins` makes it fatal for CI.

**`category` is strict, `profile` is open.** An unknown category is refused, because no consumer
has a safe fallback for it. An unknown profile is kept, reported by `dps plugins lint`, and treated
as no hint - which is exactly what an absent profile already means.

**`requires_dps` is enforced.** A plugin that declares it needs a newer DPS is refused with a
message saying so, rather than loaded and failing somewhere confusing later.

## Where to go next

- [architecture.md](architecture.md) - how it is put together and why
- [api.md](api.md) - every manifest field and every public type
- [sequence.md](sequence.md) - discovery, conflict resolution, validation
- [limitations.md](limitations.md) - what it deliberately does not do
- [future-work.md](future-work.md) - what comes next and what it waits on
- [ADR-0006](../architecture/ADR/ADR-0006-plugin-model.md) - the decisions behind all of it
