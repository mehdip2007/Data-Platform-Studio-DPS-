# Plugin SDK - Future Work

Ordered by what unblocks the most downstream work. Each entry says what it waits on, because
several are cheap to write and expensive to write early.

## Next milestone (M3 - Validation)

### Load capability modules

The Protocol and the `RULES_FACTORY` name exist; the loading does not. M3 imports the module named
by `python_module`, calls `get_rules()`, checks the result against `PluginRules`, and folds the
issues in with the core's structural invariants.

Two things to get right:

- **Import failure is a load failure**, reported like any other, not an exception that aborts
  validation.
- **The `isinstance` check must produce a good message.** "module `x.rules` does not implement
  PluginRules: no `validate` method" beats an `AttributeError` at call time.

**Waits on:** nothing. This is the next milestone.

### The remaining reference plugins

Postgres exists. Airflow, Kafka and dbt land with M3, when there are validation rules for them to
carry - a plugin with a manifest and nothing else proves less each time it is repeated.

**Waits on:** M3, deliberately. Writing four manifests now would exercise the same code path four
times and teach nothing new.

## Soon after

### A plugin authoring guide

`plugins/postgres/` and [api.md](api.md) cover the shape. A guide should cover the parts they do
not: packaging for PyPI with an entry point, choosing a `requires_dps` floor, testing a plugin
against a DPS version, and what to do when a technology does not fit any `StackCategory`.

**Waits on:** a second and third plugin, so the guide documents what was actually confusing rather
than what seems likely to be.

### Publishing `dps-plugin-sdk` and `dps-core` to PyPI

A third-party plugin cannot exist until an author can `pip install dps-plugin-sdk`. This is the
gate on the whole ecosystem thesis.

**Waits on:** the manifest format holding still across a few plugins. Publishing a contract and
then changing it is worse than publishing late.

### Plugin discovery caching

Discovery walks directories and imports entry points on every CLI invocation. Fine at ten plugins;
noticeable at a hundred, and every `dps` command pays it.

**Waits on:** evidence. Premature caching here would collide with `reload()` and with the
still-unwritten server story.

## Later

### Server-mode trust policy

When M6 lands, filesystem discovery is disabled server-side and only installed distributions are
trusted (ADR-0006). The flag has no meaning until there is a server.

**Waits on:** M6.

### Severity on load failures

Today a path-escape rejection and a typo in a field name read the same. Adding severity is easy;
knowing which failures deserve which level needs real plugins failing in real ways first.

### Manifest schema versioning in practice

`manifest_version` and the refusal path exist, but no migration has ever run. The first real bump
will reveal whether the manifest needs the full migration-chain treatment the project format has
(ADR-0004), or whether refuse-and-tell-the-author is enough for a format whose authors are
developers.

**Waits on:** a breaking manifest change actually being needed.

### A richer `TechnologyProfile`

The projection carries technology, category and profile. The recommendation engine (M4) may want
more - typical co-occurrence, maturity, licence. Each addition widens what the core knows about a
plugin, so each one should be justified by a consumer that exists.

**Waits on:** M4 saying what it needs.

## Explicitly not planned

- **A second plugin format.** One model, two locations. A YAML-only tier and a Python tier would be
  two mental models for authors, which is exactly what ADR-0006 rejected.
- **Letting plugins extend `StackCategory` or `ConnectionRole`.** Closed vocabularies are what let
  validation, recommendation and diagram generation reason exhaustively.
- **A `Plugin` dataclass in `dps-core`.** The core knows a projection, never a plugin. This is the
  load-bearing decision of ADR-0006.
- **Lifecycle hooks before M5.** Designing against an imagined generator.
