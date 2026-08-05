# CLI - Sequences

## Any `dps plugins` command

```mermaid
sequenceDiagram
    participant User
    participant main
    participant Reg as Registry
    participant SDK as plugin sources

    User->>main: dps plugins list --plugin-path ./local
    main->>main: argparse
    main->>main: _sources_for(args)
    Note over main: FilesystemSource(["./local"]),<br/>then EntryPointSource
    main->>Reg: Registry(sources, strict=...)
    main->>Reg: load()
    Reg->>SDK: discover()
    SDK-->>Reg: plugins and load failures
    alt strict, and anything wrong
        Reg-->>main: StrictModeError / DuplicatePluginError
        main-->>User: "dps: ..." on stderr, exit 1
    end
    main->>Reg: plugins(), load_failures()
    main-->>User: results on stdout, problems on stderr
```

The CLI makes no decisions of its own. Every branch above is either argument parsing or rendering;
the resolution happens in the registry.

## How the tests avoid the machine

```mermaid
sequenceDiagram
    participant Test
    participant main
    participant Reg as injected Registry

    Test->>Reg: Registry([FilesystemSource([tmp], use_defaults=False)])
    Test->>main: main(["plugins", "list"], registry=Reg)
    main->>Reg: load()
    Note over Reg: sees only tmp - not ~/.dps/plugins,<br/>not ./plugins, not installed distributions
    main-->>Test: stdout to assert on
```

Without that seam a CLI test consults the developer's home directory. The test asserting "no
plugins discovered" used to pass only because nobody running it had installed a plugin.
