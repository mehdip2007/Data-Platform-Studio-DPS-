# CLI - Future Work

The CLI grows one command per milestone, and each waits on the subsystem behind it. Adding a
command before its engine exists would mean designing the interface against an imagined one.

## Arrives with a milestone

| Command | Milestone | What it needs first |
|---|---|---|
| `dps validate [PROJECT]` | M3 | the validation engine and its rules |
| `dps recommend [PROJECT]` | M4 | the recommendation engine |
| `dps generate [PROJECT]` | M5 | the artifact generator and templates |
| `dps new` | M5 | templates, and a decision about interactive prompting |
| `dps deploy` | M9 | the deployment engine |
| `dps diff A B` | later | typed project diffing (see the project-model future work) |

`dps validate` is the interesting one: it is the first command that reads a project file *and*
consults plugins, so it is where the core and the SDK meet in anger. Worth building carefully.

## Independent of any milestone

### `--json` output

For scripting and for the eventual frontend's dev tooling. Cheap to add, and worth deferring until
something consumes it so the shape is not guessed. When it lands it should cover every command
uniformly rather than being bolted onto `plugins list`.

### A configuration file

`~/.dps/config.toml` for default plugin paths and a default project file. Needs a precedence
decision against flags and `$DPS_PLUGIN_PATH` before it is written.

### Shell completion

`argparse` has no built-in support; `shtab` would do it. Worth it once the command surface settles.

### `dps plugins new NAME`

Scaffold a plugin directory from the reference plugin. Small, and genuinely useful for the
ecosystem - but it should come after the authoring guide, so it scaffolds what the guide teaches.

## Explicitly not planned

- **A TUI.** The Canvas (M8) is the visual interface; a terminal UI would be a third front-end over
  the same model with no distinct audience.
- **Business logic in the CLI.** If the HTTP API would need it too, it belongs in the SDK or core.
- **Replacing `argparse` with a framework.** Revisit only if the command tree stops reading well.
