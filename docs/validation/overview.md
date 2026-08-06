# Validation Engine - Overview

The Canonical Project Model guarantees a project is *structurally* valid: no duplicate ids, no
dangling connections, no self-edges. It says nothing about whether the architecture makes sense.

This is the part that does — and the standard it is held to is the charter's: **explain why**, not
merely that something is wrong.

```bash
uv run dps validate docs/examples/minimal-lakehouse.yaml
```

```
kafka
  E  technology.unknown
     no plugin provides technology 'kafka', so DPS knows nothing about how to configure,
     validate or generate 'kafka'
     -> Install the 'kafka' plugin, add it to a directory on the plugin search path, or check
        the spelling. `dps plugins list` shows what is available.
  W  deps.streaming-without-consumer
     'kafka' is a streaming component with no consumer, so the events it carries are never read
     and the data goes nowhere
     -> Add a component that reads-from it, or remove it if nothing needs it.

minimal-lakehouse: 9 errors, 1 warning
```

Every issue carries what is wrong, **why it matters**, and what to do about it. That is three
separate fields, not one paragraph, so a UI can render them differently and a terse mode can drop
the last.

## In Python

```python
from dps.core.serialization import load_project
from dps.validation import Validator

report = Validator().validate(load_project("dps.project.yaml"))

report.is_valid  # no errors (warnings do not make a project invalid)
report.errors  # the issues that block generation
report.by_component()  # grouped for rendering
report.summary()  # "2 errors, 1 warning"
```

With plugins wired in — which is what the CLI does — the engine can also check settings against
each technology's schema and run the rules plugins contribute:

```python
from dps.plugin_sdk.registry import Registry

registry = Registry()
Validator(catalog=registry, settings=registry, component_rules=registry)
```

## What it checks

| Rule | Severity | |
|---|---|---|
| `graph.cycle` | error | Nothing can start first |
| `graph.isolated-component` | warning | Wired to nothing in either direction |
| `deps.streaming-without-consumer` / `-producer` | warning | Events never read, or never written |
| `deps.warehouse-without-source`, `deps.lakehouse-without-source` | warning | Nothing loads into it |
| `deps.visualization-without-source` | warning | Nothing to query |
| `deps.transformation-without-target` | warning | Models computed and discarded |
| `deps.scheduler-orchestrates-nothing` | info | An empty schedule |
| `ports.host-conflict` | error | Two components binding the same host port |
| `technology.unknown` | error | No plugin provides it |
| `technology.category-mismatch` | warning | Component and plugin disagree on the layer |
| `settings.schema` | error | Settings fail their plugin's JSON Schema |
| *plugin rules* | plugin's own | Whatever the owning technology wants to say |

## Four things worth knowing

**Most "technology" rules are category rules.** The charter's headline example, "Kafka without
consumers", is not about Kafka — it is *a streaming component with no inbound reader*, equally
true of Kinesis and Pulsar. Keying these on `StackCategory` means they work before any plugin
exists, which is most of what makes the engine useful today.

**Warnings do not make a project invalid.** An architecture mid-design is legitimately incomplete.
An engine that errors on every unfinished edge is one people learn to route around, so only
cycles, port conflicts, unknown technologies and invalid settings are errors.

**A broken rule cannot break the run.** A rule that raises becomes an `engine.rule-failed` issue
and everything else still runs — the same posture the plugin registry takes toward a plugin whose
rules explode.

**Reports are deterministic.** Sorted by severity, then rule, then components, then field path, so
a report can be diffed between runs and asserted on in a test.

## Where to go next

- [architecture.md](architecture.md) — how it is put together and why
- [api.md](api.md) — `Validator`, `ValidationReport`, `Rule`, `Issue`
- [sequence.md](sequence.md) — what happens during a run
- [limitations.md](limitations.md) — what it deliberately does not do
- [future-work.md](future-work.md) — what comes next
- [ADR-0008](../architecture/ADR/ADR-0008-validation-engine.md) — the decisions behind all of it
- [Writing rules in a plugin](../plugin-sdk/overview.md) — the other half
