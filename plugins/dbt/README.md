# dbt

The second reference plugin, and the first with code.

[`postgres/`](../postgres/) shows the common case: a manifest and a JSON Schema, no Python at all.
This one shows the escape hatch, and why it is expected to be rare.

```
dbt/
├── plugin.yaml            manifest, declaring python_module: rules
├── rules.py               the capability module
├── schemas/
│   └── settings.json      JSON Schema for Component.settings
└── README.md              this file
```

## What the schema handles, and what it cannot

Types, ranges, the `materialization` enum, the `target` pattern - all in `settings.json`, no Python
needed. That is the common case, and [`postgres/`](../postgres/) is the plugin that needs nothing
else.

`rules.py` here has one rule for each of the two reasons to write one.

**It cannot see far enough.** `dbt.ambiguous-target` - a dbt project builds against exactly one
target at a time, so a dbt component with `writes-to` connections into two warehouses is ambiguous.
That needs the project graph and the *categories* of the components at the far end of each edge. A
settings schema sees only settings.

**It cannot explain well enough.** `dbt.full-refresh-with-incremental` - an `incremental` default
combined with `full_refresh: true` means the models are incremental in name only. This *was* an
`if`/`then`/`not` in the schema, and it worked; the message it produced was:

```
should not be valid under {'properties': {'full_refresh': {'const': True}}, 'required': [...]}
```

DPS's standard is that a validator explains *why*. That does not. JSON Schema checks well but does
not always explain well, and when the two conflict, the explanation wins.

Note the contrast with `postgres/`, whose `if`/`then` stays in the schema: a positive constraint
under `then` yields "0 is less than the minimum of 1" against the right field path, which is a
perfectly good explanation. It is `not` in particular that reads badly.

## Try it

```bash
uv run dps plugins show dbt
```

```bash
uv run dps plugins lint
```

## Writing a capability module

Expose one factory, `get_rules()`, returning an object with
`validate(component, context) -> tuple[Issue, ...]`:

```python
from dps.core.issues import Issue, Severity


class MyRules:
    def validate(self, component, context):
        return ()


def get_rules():
    return MyRules()
```

`python_module: rules` resolves to `rules.py` **inside this directory** — it is a module name, not
a filename. A rule reports a problem by *returning* an issue, never by raising; an exception
escaping `validate` is treated as a defect in the plugin and reported as one.

See [ADR-0009](../../docs/architecture/ADR/ADR-0009-capability-module-contract.md) and
[docs/plugin-sdk/api.md](../../docs/plugin-sdk/api.md).
