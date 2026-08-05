# postgres

The reference DPS plugin, and the worked example the
[plugin authoring guide](../../docs/plugin-sdk/overview.md) points at.

It is deliberately the *smallest complete* plugin: a manifest and a settings schema, and nothing
else. That is enough to be discovered, listed, inspected, and to have its settings validated -
which is the whole of what M2 delivers. Templates arrive with the artifact generator (M5) and
validation rules with the validation engine (M3).

```
postgres/
├── plugin.yaml            the manifest - the only required file
├── schemas/
│   └── settings.json      JSON Schema for Component.settings
└── README.md              this file
```

## Try it

From the repository root, where `./plugins/` is on the default search path:

```bash
uv run dps plugins list
```

```bash
uv run dps plugins show postgres
```

```bash
uv run dps plugins lint
```

## What it demonstrates

**A plugin needs no Python.** There is no package here, no `__init__.py`, no entry point. The
directory *is* the plugin.

**Settings are the plugin's business, not the core's.** `max_connections` and `wal_level` mean
nothing to `dps-core`; it carries them and hands them back. This schema is the entire contract.

**JSON Schema handles conditional rules.** The `if`/`then` at the bottom of `settings.json`
expresses "`wal_level: logical` requires at least one replication slot" declaratively. This is why
the Python escape hatch (`python_module`) is expected to be rare rather than routine - most of what
looks like it needs code does not.

**Path-referenced beats inline for anything sizeable.** `settings_schema` is a separate file, so
editors validate it, `check-jsonschema` can run over it in CI, and it can `$ref` shared
definitions. Inline mappings are accepted too, and are the better choice for a five-line schema.

## Writing your own

Copy this directory, change `name`, and edit the schema. See
[docs/plugin-sdk/api.md](../../docs/plugin-sdk/api.md) for every manifest field and
[ADR-0006](../../docs/architecture/ADR/ADR-0006-plugin-model.md) for why the format is shaped this
way.
