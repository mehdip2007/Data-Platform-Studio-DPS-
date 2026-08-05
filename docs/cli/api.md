# CLI - Command Reference

```
dps plugins list [--plugin-path DIR]... [--strict-plugins]
dps plugins show NAME [--plugin-path DIR]... [--strict-plugins]
dps plugins lint [--plugin-path DIR]... [--strict-plugins]
```

## Common flags

**`--plugin-path DIR`** - Search `DIR` before the defaults. Repeatable; earlier entries win a
conflict. Additive: the defaults (`./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH`, and
installed entry points) are still searched.

**`--strict-plugins`** - Turn two normally-reported conditions into errors: a plugin that failed to
load, and a name supplied by more than one source. For CI, where an ambiguous or broken plugin set
should fail the build rather than resolve quietly.

## `dps plugins list`

Every resolved plugin, sorted by name, with its category and the source it was resolved from.
Shadowed sources are named inline.

```
postgres  storage  (shadowed by: entrypoint:dps-plugin-postgres)
          source: filesystem:/home/me/project/plugins/postgres
```

Load failures and warnings go to stderr. Exit code is `0` regardless - the command answers "what
have I got", and does so usefully even when something is broken.

## `dps plugins show NAME`

Prints the manifest. Optional fields appear only when set, so the output reflects what the author
actually wrote:

```
name: postgres
version: 0.1.0
manifest_version: 1
category: storage
profile: oltp
requires_dps: >=0.2
settings_schema: schemas/settings.json
source: filesystem:/home/me/project/plugins/postgres
```

An unrecognised `profile` is shown with a marker, since it is silently ignored by the
recommendation engine:

```
profile: vector-search  (unknown, treated as no hint)
```

Exit code `1` if no plugin has that name.

## `dps plugins lint`

Reports every load failure and every warning, and exits non-zero if there was one. Warnings today
mean an unrecognised `profile` slug - the reporting that keeps the open enum from fragmenting
unnoticed (ADR-0006).

```
$ dps plugins lint
1 plugin(s) discovered, no problems found.
```

```
$ dps plugins lint
dps: plugin not loaded: filesystem:/plugins/x: Invalid manifest in ...: field 'version' is required
dps: vec: profile 'vector-search' is not a known DeploymentProfile and is treated as no hint.
```

## Exit codes

| Code | When |
|---|---|
| 0 | Success; `list` also returns 0 when it reported failures |
| 1 | `show` found nothing, `lint` found a problem, or `--strict-plugins` tripped |
