# ADR-0007: Add `DATA_QUALITY` to `StackCategory`

## Status

Accepted (2026-08-05, M2).

## Context

`StackCategory` is the closed vocabulary of "what layer of the data platform a component belongs
to". The docstring in `core/src/dps/core/model/enums.py` states plainly why the vocabulary is closed
rather than plugin-extensible: the recommendation engine, the validation engine, and the diagram
generator all reason over these values. An open vocabulary would mean each of those subsystems has
to handle values it has never seen. ADR-0003 promised that the vocabulary is closed and that adding
to it is a decision.

The current members are:

```
infrastructure, storage, streaming, processing, transformation, scheduling,
warehouse, lakehouse, visualization, monitoring, observability, security, machine-learning
```

M2's plugin SDK makes the gap concrete: there is **no honest home for data-quality tooling**.
Great Expectations and Soda are separately deployed services that assert expectations over data at
runtime. They are not:

- `monitoring` or `observability` - those are about **infrastructure** health (Prometheus, Grafana);
- `transformation` - that is where dbt *runs*, but a quality service does not transform data;
- `storage` or `warehouse` - they hold no data of their own.

A `DATA_QUALITY` plugin written today has nowhere to declare its `category`. This ADR adds the
member and, just as importantly, draws the boundary around what it covers - because "data quality"
is adjacent to catalog, lineage, and governance, and conflating them is a category error that will
corrupt the model and the graph.

## Decision

### Add one member

```python
class StackCategory(StrEnum):
    ...
    DATA_QUALITY = "data-quality"
```

It is the honest home for **separately deployed services that assert expectations over data at
runtime** - Great Expectations, Soda, and equivalents.

### dbt tests are NOT a `DATA_QUALITY` component

**dbt tests are a capability of the dbt `transformation` plugin, expressed as settings on the dbt
component - not a second component under `data-quality`.** If this is not stated explicitly,
someone will model dbt twice: once under `transformation` (where it belongs) and once under
`data-quality` (because "tests"). The project graph would then carry an edge that does not exist in
the running system, topological ordering would be wrong, and the recommendation engine would reason
against a phantom dependency.

The rule: **a component of category `data-quality` is a separately deployed service.** A capability
of another component - dbt tests, Airflow sensors, Kafka consumer-group checks - stays as settings
on the component that owns it.

### This is one category, not a family

`DATA_QUALITY` is added **alone**. It does **not** implicitly cover catalog, lineage, or governance.

- **Catalog and lineage** (OpenMetadata, DataHub, Marquez, Atlas) are about *metadata and provenance*
  over data, not quality. They are not quality tools and filing them here is a category error.
- **Governance** (access policies, PII classification, retention) is a separate concern again.

Each of those is its own future decision. Stating that explicitly here - rather than letting
`data-quality` become a catch-all - means the next person does not have to re-derive the boundary,
and nobody files GE and DataHub under the same category by default.

### Versioning

Adding an enum member is **additive and backward-compatible**: every existing project file still
validates, so there is **no `schema_version` bump**.

The reverse is not safe: a project file *using* `data-quality` on an older DPS that lacks the member
fails with "not a valid enumeration member" rather than an actionable "upgrade DPS". That is the
same diagnosability gap that motivates `requires_dps` in
[ADR-0006](ADR-0006-plugin-model.md). It is worth noting, but **not** worth building a
project-file minimum-version field for yet - that is speculative until someone actually hits it.
The pattern to reuse, when it is needed, is the same `requires_dps` / `UnsupportedSchemaVersionError`
shape.

## Alternatives considered

**Reuse `monitoring` or `observability` for data-quality tools.** Avoids touching the vocabulary.
Rejected: those categories are about infrastructure health. Conflating "is Postgres up?" with "is
the data in Postgres correct?" makes both the recommendation engine and generated documentation
wrong, and gives users no honest slot for a quality service.

**Fold data-quality into `transformation`.** Tempting, because dbt lives there and dbt runs tests.
Rejected for the same reason the dbt-tests rule exists: a quality *service* (GE, Soda) is not a
transformation, and the two have different deployment shapes, different connections, and different
graph roles.

**Add a family at once (`DATA_QUALITY`, `CATALOG_LINEAGE`, `GOVERNANCE`).** Maximally complete.
Rejected: each of those is a distinct concern with its own deployment shape and graph semantics, and
none of them is forced by M2's scope. Adding them speculatively violates the closed-vocabulary
promise just as much as leaving them out would, in the other direction - it commits the system to
categories no engine yet reasons about. One category, the one M2 needs; the rest are their own ADRs
when the milestone that needs them arrives.

**A freeform `category` string.** Rejected: the closed vocabulary is load-bearing for three engines
(ADR-0003, `enums.py` docstring). Opening it is precisely the silent architecture change the ADR
process exists to prevent.

**A separate `data-quality` field on components rather than a category.** Rejected: a component's
category is structural and singular; a parallel field duplicates the concept and forces every
consumer to reconcile two sources of truth.

## Consequences

- The model has an honest slot for Great Expectations, Soda, and equivalents. A plugin can declare
  `category: data-quality` and be loaded by the M2 registry without coercion.
- The dbt-tests rule prevents a phantom-edge modeling bug that would otherwise be found the hard
  way - in a wrong topological order, or in a recommendation that invents a dependency.
- `StackCategory` has fourteen members. The recommendation engine, validation engine, and diagram
  generator must all handle the new value; the change is mechanical but touches three consumers.
- The committed JSON Schema (`docs/reference/project-model.schema.json`) must be regenerated via
  `make schema`, and the change verified by `make schema-check` in the same commit.
- Catalog, lineage, and governance remain deliberately unaddressed. That is a feature, not a gap:
  each gets its own ADR when the milestone that needs it arrives.

## Future considerations

- **Catalog and lineage.** When a milestone needs OpenMetadata, DataHub, or Marquez, add a
  `CATALOG_LINEAGE` (or separate `CATALOG` and `LINEAGE`) category via its own ADR. Do not retrofit
  them into `DATA_QUALITY`.
- **Governance.** Access policies, PII classification, and retention are a further separate
  decision. Do not assume `DATA_QUALITY` covers them.
- **Project-file minimum version.** If the "older DPS, newer project file" diagnostic gap becomes a
  real support burden, revisit alongside the `requires_dps` mechanism from ADR-0006. Not before.
- **Connection roles for quality.** A `data-quality` component typically `queries` the data it
  asserts over; the existing `ConnectionRole.QUERIES` covers this. If a distinct role is needed
  (`asserts-over`, `validates`), it is its own ADR - the roles vocabulary is closed for the same
  reason the categories are.
