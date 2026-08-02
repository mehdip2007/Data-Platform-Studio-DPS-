# Coding Standards

Strict typing everywhere. The gate is [ADR-0005](ADR/ADR-0005-tooling-and-quality-gates.md); this
document is the human-readable version of it.

## Python

**Stack:** Python 3.12+, Pydantic v2, FastAPI (M6), SQLAlchemy and Alembic (M6), Jinja2 (M5).

**Tooling:** `ruff` for both linting and formatting, `mypy` in strict mode, `pytest` with branch
coverage, `hypothesis` for properties.

> **`black` is not used.** The charter names both `black` and `ruff`; ruff's formatter is a black
> reimplementation, so running both means two tools competing over the same files. Ruff is the
> single source of truth. Recorded in [ADR-0005](ADR/ADR-0005-tooling-and-quality-gates.md).

**Line length 100.** Long enough for a descriptive name plus its type, short enough to read two
files side by side.

**Absolute imports only.** Relative imports are banned by lint, because absolute imports make the
dependency direction of [ADR-0001](ADR/ADR-0001-clean-architecture.md) visible at the top of every
file.

**Docstrings are required on public API** (ruff `D`, Google convention) and must say *why*, not
restate the signature. `Args`/`Returns`/`Raises` sections on anything that takes arguments, returns
something non-obvious, or raises.

**Annotations are required** (ruff `ANN`). `Any` needs a `# noqa: ANN401` with a reason.

**Errors explain why.** Every error carries structured attributes alongside a message stating what
is wrong *and* why it is a problem. `dps.core.errors` is the reference.

## Module size and shape

No god modules. If a file is accumulating unrelated concepts, split it before it gets large.
`core/src/dps/core/model/` is the pattern: one concept per module, re-exported from the package
`__init__`.

Every module should be removable, replaceable, testable, mockable, versionable, documentable and
independently deployable. If a proposed module fails several of those, the boundary is wrong.

## Immutability

Model types are frozen with `extra="forbid"`. Collection fields are `tuple`, never `list`; open
mappings use `ImmutableMapping`, which freezes recursively. Pydantic's `frozen=True` alone does
*not* freeze containers - that hole has to be closed by the field types.

## TypeScript (M7, M8)

**Stack:** React, Next.js, TypeScript, Tailwind, React Flow, Monaco Editor.

**Tooling:** eslint and prettier, `tsc --strict`, Vitest for units, Playwright for end-to-end.

`strict: true`, no implicit `any`, and no `as` casts that are really assertions - narrow instead.

## Tests

Every feature gets positive, negative, boundary, and invalid-configuration tests. Plugin
compatibility tests once plugins exist.

Test names state the behaviour, not the method: `test_without_component_also_removes_its_connections`,
not `test_without_component_2`.

Property-based tests for anything with a round-trip or an invariant. They are worth the effort:
the round-trip property is what surfaced the control-character defect in
[ADR-0003](ADR/ADR-0003-canonical-project-model.md).

Coverage floor is 90% on `dps.core`, with branch coverage. A floor is not a target - it catches
the module added with no tests at all.

## Commits and reviews

The Definition of Done in [13-documentation-strategy.md](13-documentation-strategy.md) applies to
every change. `make check` must pass before review, and documentation is part of the change, not a
follow-up.
