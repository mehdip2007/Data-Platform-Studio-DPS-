# dps-plugin-sdk

The Plugin SDK for [Data Platform Studio](../README.md): everything an author needs to write,
package, and distribute a DPS plugin.

`dps-plugin-sdk` sits one layer out from `dps-core` (see
[ADR-0001](../docs/architecture/ADR/ADR-0001-clean-architecture.md)). It depends on `dps-core` for
the ports it implements (`SettingsSchemaResolver`, `TechnologyCatalog`), and it carries
`jsonschema` for settings validation — a dependency deliberately kept out of the core so the core
stays thin ([ADR-0006](../docs/architecture/ADR/ADR-0006-plugin-model.md)).

A plugin is a directory containing a `plugin.yaml` manifest, plus its templates, settings schemas,
docs, and examples. That is the only definition. DPS finds such a directory two ways:

- **Filesystem** — `./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH`.
- **Entry point** — an installed distribution declares
  `[project.entry-points."dps.plugins"]` resolving to the same directory.

See [ADR-0006](../docs/architecture/ADR/ADR-0006-plugin-model.md) for the full plugin model and
[ADR-0007](../docs/architecture/ADR/ADR-0007-data-quality-category.md) for the `data-quality`
category.
