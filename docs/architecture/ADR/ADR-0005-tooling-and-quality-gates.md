# ADR-0005: Toolchain and quality gates

## Status

Accepted (2026-08-02, M1).

## Context

The charter's Definition of Done requires that type checking, linting, formatting and tests pass.
Before M1 none of those commands existed, so the Definition of Done was aspirational. A gate that
cannot be run is not a gate.

The charter also names both `black` and `ruff` under formatting. Ruff's formatter is a
reimplementation of black, so running both means two tools competing over the same files, two
configuration blocks, and a class of CI failure where each tool undoes the other's work.

## Decision

**Ruff is the single source of truth for both linting and formatting.** `black` is not used. This
is a deliberate, recorded deviation from the charter, taken because the two tools produce the same
style and only one of them can own the files. It was confirmed with the project owner before
implementation.

The gate, in the order CI runs it:

| Stage | Command |
|---|---|
| Format | `ruff format --check .` |
| Lint | `ruff check .` |
| Types | `mypy` (strict, over `core/src/dps`, `tests`, `scripts`) |
| Tests | `pytest --cov` |
| Schema drift | `python scripts/generate_schema.py --check` |

`make check` runs all of it locally and is exactly what CI runs. `.pre-commit-config.yaml`
mirrors it.

Supporting choices:

- **Ruff rule set is broad**, including `D` (docstrings, Google convention) and `ANN`
  (annotations). Documentation is part of the Definition of Done, so an undocumented public
  function should fail the build rather than a review.
- **Relative imports are banned** (`flake8-tidy-imports`). Absolute imports make the dependency
  direction of [ADR-0001](ADR-0001-clean-architecture.md) visible at the top of every file.
- **mypy runs in strict mode** with the Pydantic plugin. Tests and scripts are checked too - a
  test that does not type-check is testing something other than the API users will write.
- **Coverage gate at 90%** on `dps.core`, measured with branch coverage. The M1 core is at 100%.
- **Hypothesis** is a first-class test dependency, not an extra. Round-trip fidelity is a property,
  and it is what found the control-character defect recorded in
  [ADR-0003](ADR-0003-canonical-project-model.md).
- **CI matrix on 3.12 and 3.13**, matching `requires-python` from
  [ADR-0002](ADR-0002-monorepo-and-packaging.md).

## Alternatives considered

**`black` for formatting plus `ruff` for linting, as the charter literally says.** Matches the
written spec. Rejected: the output is the same, and two formatters is a standing source of CI
churn. The deviation is recorded here rather than made silently.

**Ruff's default (small) rule set.** Less noise, faster to adopt. Rejected: `D` and `ANN` in
particular enforce charter requirements that would otherwise depend on reviewer diligence.

**Pyright instead of mypy.** Faster and often sharper inference. Rejected for now: mypy's Pydantic
plugin understands model `__init__` signatures, which is most of what there is to check in a model
layer, and mypy is the tool named in the charter.

**No coverage gate**, on the argument that coverage measures the wrong thing. Partly true, and a
floor still catches the case that matters: a module added with no tests at all.

**Deferring CI until there is more code.** Rejected. The point of M1 including the toolchain is
that the first module lands already gated, rather than a gate being retrofitted onto code that
does not pass it.

## Consequences

- The Definition of Done is now checkable: `make check` is the answer to "is this done".
- Contributor setup is `uv sync`, then `make check`.
- A broad lint set means some rules will occasionally be wrong for a given line. The escape hatch
  is a targeted `# noqa: RULE` with a reason, not widening the ignore list.
- The `black` deviation must be reflected in `docs/architecture/11-coding-standards.md` so the two
  documents do not contradict each other.

## Future considerations

- **import-linter** to enforce the ADR-0001 dependency rule as a check rather than a convention.
- **Frontend gates** (eslint, prettier, vitest, playwright) will need their own CI job and their
  own `make` targets, sharing the same one-command entry point.
- **Mutation testing** on the validation engine once M3 exists - that is where a passing test
  suite is least reassuring.
- **Performance tests** are listed in the charter's pyramid and are not yet meaningful. Revisit
  when a generator exists and there is a pipeline whose runtime a user would notice.
