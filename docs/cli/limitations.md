# CLI - Known Limitations

## By design

**It does almost nothing.** Parse, delegate, print. Anything the M6 HTTP API would also need lives
in the SDK or the core instead. A thin CLI is the goal, not a stage.

**No configuration file.** Flags and environment variables only. A `~/.dps/config.toml` is an
obvious future addition and would need a decision about precedence against flags and
`$DPS_PLUGIN_PATH` - which is a decision, so it waits for a real need.

**No colour or progress output.** Output is expected to be piped and diffed.

**`--plugin-path` is additive.** There is no flag to search *only* the given paths. The library
supports it (`FilesystemSource(use_defaults=False)`), but no user has needed it, whereas tests -
which do - construct the source directly.

## Current limits

**Only `plugins` commands exist.** No `validate`, `generate`, `new`, or `deploy`. Each waits on the
milestone that gives it something to do.

**`plugins list` output is not machine-readable.** No `--json`. Easy to add; nothing consumes it
yet, and inventing a format before there is a consumer usually means inventing the wrong one.

**No shell completion.** Worth adding once the command surface stops changing every milestone.

**Strict mode reports the first problem only.** `dps plugins lint` is the tool for the full list.

## Not defects

- **`plugins list` exits 0 even when plugins failed to load.** It answers "what have I got", and
  should stay useful when something is broken. `lint` is the command that fails.
- **Failures go to stderr, not stdout.** So `dps plugins list | grep x` works without losing them.
