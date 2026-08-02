# ADR-0001: Clean Architecture with dependency inversion

## Status

Accepted (2026-08-02; originally accepted at repository bootstrap, expanded to the full ADR
shape when the first code landed in M1).

## Context

DPS generates many kinds of output - Docker Compose, Helm, Terraform, dbt profiles, Airflow DAGs,
documentation, diagrams - for many technologies, and intends to accept third-party plugins for
technologies its authors have never seen. Two failure modes are near-certain without a structural
rule:

1. **Generator-shaped truth.** Each generator grows its own idea of what a platform is, and the
   Compose output and the Helm output slowly stop describing the same architecture.
2. **A core that knows about everything.** Adding Postgres support means editing the core; adding
   ClickHouse means editing it again. The core becomes the union of every technology DPS has ever
   supported, and the plugin ecosystem never materialises because a plugin cannot do anything the
   core has not already anticipated.

Both are failures of dependency direction.

## Decision

Dependencies point inward, toward the Canonical Project Model.

- `core/` is the innermost layer. It depends on the Python standard library, Pydantic and PyYAML,
  and on nothing else inside DPS.
- `core/` must never import from `backend/`, `frontend/` or `plugins/`. Its `pyproject.toml`
  cannot express those dependencies, so the rule is enforced by packaging as well as by review.
- Where the core needs something an outer layer owns, it declares a **port** - a
  `typing.Protocol` in `dps.core.ports` - and the outer layer supplies the implementation. The
  abstraction lives with the consumer, not with the provider.
- Every generator, validator and recommender is a *consumer* of the project model. None of them
  owns state, and none of them may be the place where a fact about the architecture first exists.

## Alternatives considered

**A layered architecture without inversion** (core depends on a plugin registry module).
Simpler to write, and immediately fatal to the plugin ecosystem: the core would have to import
plugin code, so a third-party plugin could not be added without changing the core.

**A plugin-free monolith**, with technologies as a large `match` statement in the core. Fastest
path to a demo. Every technology added would touch the same files, so contributions would conflict
constantly, and the core would grow without bound.

**Hexagonal architecture with a formal application-service layer** between the core and the API.
This is close to what was chosen and may still arrive with M6, but introducing the extra layer
before there is an API to serve would be structure without a load to bear.

## Consequences

- Adding a technology means adding a plugin, never editing the core. That is the property the
  whole product depends on.
- The core cannot statically type technology-specific configuration, because typing it would
  require knowing the technologies. This is the cost, and it is paid explicitly in
  [ADR-0003](ADR-0003-canonical-project-model.md) through a two-layer typing scheme.
- Ports must be designed before the implementations that satisfy them, which means some
  abstractions are written slightly ahead of their first real use - accepted deliberately, but
  each one needs a concrete near-term consumer to justify it.
- Testing the core requires no plugins, no database and no HTTP. The M1 suite runs in seconds.

## Future considerations

- An import-linter contract in CI would turn "core must not import outward" from a convention
  into a check. Worth adding once `backend/` exists and there is something to violate.
- If the number of ports grows past a handful, they should be grouped by the subsystem that
  implements them rather than kept in one flat package.
