# Recommendation Engine - Overview

Validation says what is wrong and, in `remedy`, often says what would fix it in prose. This is the
part that turns that prose into an actual, reviewable change to the model — and never proposes a
change it has not itself verified is safe.

```bash
uv run dps recommend docs/examples/minimal-lakehouse.yaml
```

```
recommend.connect-streaming-producer:spark:writes-to:kafka
  Connect 'Stream Processing' to 'Event Bus' (writes-to), addressing 'deps.streaming-without-producer'.
  components: spark, kafka

recommend.known-technology:minio:postgres  (rejected)
  Replace 'minio''s unknown technology 'minio' with 'postgres', installed and in the same storage category.
  -> would introduce: [error] settings.schema minio: Additional properties are not allowed ('buckets', 'console_enabled' were unexpected)

1 suggestion, 1 rejected
accept one with: dps recommend --accept ID
```

Two things are worth noticing in that output before anything else. First, a suggestion is only
ever offered once the engine has checked that accepting it does not make the project worse — the
second suggestion above is not offered, and stays visible with the reason it was held back rather
than disappearing. Second, "accept" is a real operation: `--accept ID` applies exactly that
suggestion and writes the result, nothing more.

## In Python

```python
from dps.core.serialization import load_project
from dps.recommendation import Recommender
from dps.validation import Validator

project = load_project("dps.project.yaml")
validator = Validator()
report = Recommender(validator=validator).recommend(project, validator.validate(project).issues)

report.suggestions  # verified safe to apply
report.rejected  # proposed, then held back, with why
report.failures  # a rule or a suggestion that raised
```

With the plugin registry wired in — which is what the CLI does — the recommender can also suggest
an installed technology in place of an unknown one:

```python
from dps.plugin_sdk.registry import Registry

registry = Registry()
Recommender(
    catalog=registry,
    validator=Validator(catalog=registry, settings=registry, component_rules=registry),
)
```

## What it proposes

| Rule | Responds to | Proposes |
|---|---|---|
| `recommend.connect-streaming-consumer` | `deps.streaming-without-consumer` | An existing processing/transformation component reading the stream |
| `recommend.connect-streaming-producer` | `deps.streaming-without-producer` | An existing component writing into the stream |
| `recommend.connect-warehouse-source` | `deps.warehouse-without-source` | An existing component loading data into the warehouse |
| `recommend.connect-lakehouse-source` | `deps.lakehouse-without-source` | An existing component writing tables into the lakehouse |
| `recommend.connect-visualization-source` | `deps.visualization-without-source` | An existing data source for the visualization tool to query |
| `recommend.connect-transformation-target` | `deps.transformation-without-target` | An existing warehouse/lakehouse for the transformation to write into |
| `recommend.connect-scheduler-target` | `deps.scheduler-orchestrates-nothing` | An existing processing/transformation component for the scheduler to orchestrate |
| `recommend.known-technology` | `technology.unknown` | An installed technology, in the same category, to replace the unknown one |

## Four things worth knowing

**Every suggestion is a single `Project.with_*` call.** There is no generic patch or diff format —
`apply()` calls exactly one of the model's own derivation methods (ADR-0010). This is what the
`Project` docstring already anticipated: values that "can be diffed, reviewed, and discarded."

**Nothing invents a new component.** Given "a warehouse with no source", the engine wires an
*existing* component to it — it never decides which technology should fill a missing layer. That
judgement call is left to the AI advisor the port in `advisor.py` exists for (M10).

**A suggestion is only offered if applying it introduces no new error.** The engine applies each
suggestion to a throwaway candidate and re-runs the real `Validator` on it — not an approximation,
the actual rule set the rest of the system holds the project to.

**Rejections and failures are never silent.** A suggestion held back for making things worse, or a
rule that raised, is reported in its own bucket of `RecommendationReport` — the same "never
silent" standard `ValidationReport` is held to.

## Where to go next

- [architecture.md](architecture.md) — how it is put together and why
- [api.md](api.md) — `Recommender`, `RecommendationReport`, `Suggestion`, `RecommendationRule`
- [sequence.md](sequence.md) — what happens during a run
- [limitations.md](limitations.md) — what it deliberately does not do
- [future-work.md](future-work.md) — what comes next
- [ADR-0010](../architecture/ADR/ADR-0010-recommendation-representation.md) — the decisions behind all of it
- [The validation engine](../validation/overview.md) — what feeds it
