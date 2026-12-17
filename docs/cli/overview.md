# CLI - Overview

`dps` is the command-line entry point. It is the outermost layer of the architecture: it parses
arguments, calls into the plugin SDK and the core, and prints results. No business logic lives
here, and none should.

## Commands

```bash
dps plugins list          # discovered plugins, their source, and any shadowing
dps plugins show NAME     # one plugin's manifest
dps plugins lint          # problems: load failures and non-fatal warnings

dps validate [FILE]       # what is wrong with a project, and why
dps recommend [FILE]      # fixes for what validation found; --accept ID applies one
dps generate [FILE] -o D  # render a validated project into Docker Compose
dps deploy [FILE]         # validate, generate, check secrets, docker compose up (--dry-run)
dps status [FILE]         # docker compose ps for the project
dps teardown [FILE]       # docker compose down (--volumes deletes data)

dps projects save [FILE]  # store a project as a new version
dps projects list         # every project in the store
dps projects versions N   # every version of one project, newest first
dps projects load NAME    # write a stored project out as YAML
dps projects delete NAME  # remove a project and all its versions (needs --yes)
```

Every command that reads a project file defaults to `dps.project.yaml`. The deploy commands are
documented in [docs/deployment/api.md](../deployment/api.md).

Common flags on the plugin-aware subcommands - everything except `dps projects`, which touches no
plugins:

| Flag | Effect |
|---|---|
| `--plugin-path DIR` | Search `DIR` ahead of the defaults. Repeatable. |
| `--strict-plugins` | Fail on load failures and on name conflicts between sources. For CI. |

`dps projects` takes `--database-url` instead, or reads `$DPS_DATABASE_URL`. It is also the one
group that touches an async API: the bridge is a single `asyncio.run` at the CLI boundary
([ADR-0012](../architecture/ADR/ADR-0012-project-persistence.md)), which is why the CLI's own tests
for it are synchronous.

## Try it

From the repository root, where [`plugins/postgres/`](../../plugins/postgres/) is on the default
search path:

```bash
uv run dps plugins list
```

```
postgres  storage
          source: filesystem:/path/to/repo/plugins/postgres
```

```bash
uv run dps plugins show postgres
```

Anything that could not be loaded is reported on stderr, so a plugin you expected to see never
just fails to appear:

```
dps: plugin not loaded: filesystem:/path/to/broken: Invalid manifest in ...: field 'version' is required
```

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success. `plugins list` returns 0 even when some plugins failed to load - it reports them. |
| `1` | `show` found no such plugin, `lint` found a problem, or `--strict-plugins` tripped. |

`list` and `lint` differ on purpose: `list` answers "what have I got", and is still useful when
something is broken. `lint` answers "is anything wrong", and exits non-zero when there is.

## Where to go next

- [architecture.md](architecture.md) - why there is so little here
- [api.md](api.md) - the full command surface
- [sequence.md](sequence.md) - what a command actually does
- [limitations.md](limitations.md) - what it is not
- [future-work.md](future-work.md) - commands that arrive with later milestones
