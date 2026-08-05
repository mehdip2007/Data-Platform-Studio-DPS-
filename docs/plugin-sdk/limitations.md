# Plugin SDK - Known Limitations

What the SDK deliberately does not do, and what it cannot do. Each entry says which it is, because
the two need different responses.

## By design

### A filesystem plugin can be dropped in without ceremony

That is the point, and it is also the risk. Once `python_module` loading lands in M3, a directory
in `~/.dps/plugins/` executes code. On a laptop that is the same trust level as anything else the
user has installed; in the M6 backend it would not be.

The plan (ADR-0006) is that server mode disables filesystem discovery entirely, so the question
does not arise there. Until M6 exists there is nothing to disable, and stating the rule now is
worth more than implementing a flag nothing reads.

### `templates` and `python_module` are parsed but not used

Reserved fields. `templates` is consumed by the artifact generator (M5) and `python_module` by the
validation engine (M3). They are in manifest v1 so that neither milestone needs a version bump,
and their paths are confined today even though nothing reads them yet.

### Lifecycle hooks are excluded

`PluginRules` covers validation only. `on_load`, `before_generate` and `after_generate` are
deliberately absent: `before_generate` needs a generation-context type that does not exist, so
designing it now would mean M5 either inheriting a wrong abstraction or breaking every plugin in
its first release.

### The `profile` vocabulary can fragment

An open enum means two plugins can write `vector` and `vector-search` and neither is refused.
`dps plugins lint` reports unknown slugs, which makes the fragmentation visible, but nothing
prevents it. That is the accepted cost of not requiring an ADR before a plugin can ship.

### Version comparison is PEP 440, not per-technology

`requires_dps` is compared with `packaging`. This is about *DPS's* version, which is ours and is
PEP 440. A plugin's own `version` and a component's technology version are still free-form strings
the core does not parse, because version semantics differ per technology (ADR-0003).

## Current implementation limits

### A plugin's own dependencies are not resolved

A filesystem plugin that needs a Python library has no way to say so. Entry-point plugins get this
for free from pip. This is one of the real asymmetries between the two distribution paths, and it
is why entry points exist alongside the filesystem.

### `reload()` is coarse

It discards everything and rediscovers. Fine for a CLI and adequate for a first backend; a
long-running server with many plugins would want incremental invalidation. No consumer needs that
yet.

### Load failures are collected, not ordered by severity

`load_failures()` returns them in discovery order. A plugin rejected for a path escape reads the
same as one with a typo in a field name. If the list ever gets long enough for that to matter, the
failure needs a severity.

### Strict mode reports the first failure, not all of them

`--strict-plugins` raises on the first problem. For CI that is usually right - the build stops -
but `dps plugins lint` is the better tool when you want the whole list.

### No plugin authoring guide yet

[`plugins/postgres/`](../../plugins/postgres/) plus [api.md](api.md) is what exists. A guide that
walks through publishing to PyPI, versioning against `requires_dps`, and testing a plugin should
follow once a second plugin has shown which parts are actually confusing.

## Not defects

Worth stating, because they look like gaps:

- **No compatibility validation.** "Kafka without consumers", port conflicts - that is the
  validation engine, M3. The SDK provides the schema those rules will consult.
- **No templates rendered.** M5.
- **Only one reference plugin.** Airflow, Kafka and dbt land with M3, when there are rules for them
  to carry.
- **The CLI is thin.** Deliberately - see [docs/cli/](../cli/overview.md).
