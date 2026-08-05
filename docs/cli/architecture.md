# CLI - Architecture

## Position in the system

```
   dps-cli  ->  dps-plugin-sdk  ->  dps-core
```

The outermost layer (ADR-0001). It depends on everything; nothing depends on it.

## There is deliberately very little here

`dps-cli` is one module, `dps/cli/main.py`, and it should stay that way. Every command follows the
same shape:

1. `argparse` turns argv into a namespace.
2. `_sources_for(args)` builds the discovery sources the flags ask for.
3. `_registry_for(args)` wraps them in a `Registry`.
4. A `_print_*` function renders the result.

The moment a command needs to *decide* something rather than render something, that decision
belongs in the SDK or the core. The test for whether logic is in the wrong place: could the M6 HTTP
API need it too? If yes, it does not belong here.

## Two seams worth knowing

**`main(argv, registry=None)`** takes an optional registry. That is the injection point that makes
the CLI testable: discovery otherwise consults the developer's home directory and whatever is
installed on the machine, so a test asserting "no plugins discovered" would pass or fail for
reasons unrelated to the CLI. Every CLI test supplies its own registry.

**`_sources_for(args)`** is separate from `_registry_for(args)` so a test can assert the search
path the flags build without running discovery over it.

## Stdlib only

`argparse`, not Click or Typer. The dependency surface of the tool a user installs first is worth
keeping at zero, and three subcommands do not need a framework. This is worth revisiting if the
command surface grows past what a flat `argparse` tree reads well as - but not before.

## Output conventions

- Results on **stdout**, problems on **stderr**. `dps plugins list | grep postgres` should work
  while failures remain visible.
- Every problem line is prefixed `dps:`.
- No colour, no spinners, no progress bars. Output is expected to be piped.
