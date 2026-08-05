# dps-cli

The command-line interface for [Data Platform Studio](../README.md).

`dps-cli` is the outermost layer of the architecture
([ADR-0001](../docs/architecture/ADR/ADR-0001-clean-architecture.md)). It depends on `dps-core` for
the model and ports, and on `dps-plugin-sdk` for discovery and the registry. Nothing depends on it.

```bash
pip install dps-cli   # pulls dps-core and dps-plugin-sdk automatically
dps plugins list      # show discovered plugins and where each came from
dps plugins show NAME # show one plugin's manifest
```

The CLI ships from the first M2 commit, even as a stub, so the milestone has something runnable on
day one (ADR-0006).
