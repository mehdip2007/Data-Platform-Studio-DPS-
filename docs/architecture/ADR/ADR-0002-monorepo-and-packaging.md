# ADR-0002: Monorepo layout and Python packaging

## Status

Accepted (2026-08-02, M1).

## Context

The repository is a monorepo containing a Python core, a Python backend, a TypeScript frontend, a
plugin ecosystem, templates and deployment assets. Before M1 there was no build system at all, so
this decision had to be made before any code could be written or any command documented.

The packaging choice has to satisfy several constraints at once:

- The dependency rule from [ADR-0001](ADR-0001-clean-architecture.md) must be enforceable, not
  merely documented.
- Third-party plugins must be installable and discoverable without being inside this repository.
- A contributor must be able to run everything with one command, on a clean machine.
- Each package must be independently versionable and publishable, because `dps-core` is a
  library that plugin authors will depend on.

## Decision

**A uv workspace with one distribution per top-level Python directory.**

- The repository root is a virtual project (`[tool.uv] package = false`) that owns the shared
  tool configuration - ruff, mypy, pytest, coverage - and the dev dependency group.
- `core/` publishes the distribution `dps-core`, exposing the import package `dps.core` from a
  `src/` layout.
- `backend/` and each plugin will add their own `pyproject.toml` to the same workspace as they
  arrive.
- `dps` is a **PEP 420 implicit namespace package**: there is deliberately no `src/dps/__init__.py`
  in any distribution, so `dps-core` and a future `dps-backend` can both contribute to `dps.*`
  without either owning the namespace.
- `requires-python = ">=3.12"`, with CI running 3.12 and 3.13.
- `dps-core` depends only on `pydantic` and `pyyaml`.

Third-party plugins are *not* expected to publish into the `dps` namespace. They will be
discovered through entry points (M2), so a plugin can be called anything and live anywhere.

## Alternatives considered

**A single root package** (`dps/` at the repository root, one `pyproject.toml`). Simplest, and it
makes the ADR-0001 dependency rule unenforceable: with one distribution, nothing prevents
`core/` from importing `backend/` except reviewer attention. Rejected for that reason alone.

**Poetry.** Mature and widely known, but it has no first-class workspace concept, so a monorepo
needs path dependencies maintained by hand. uv is also roughly an order of magnitude faster,
which matters for a CI matrix.

**Flat import packages** (`dps_core`, `dps_backend`). Avoids namespace-package subtleties
entirely. Rejected because `from dps.core.model import Project` reads better than
`from dps_core.model import Project` for a platform that intends to have many packages, and PEP
420 support in hatchling, uv and mypy is now unremarkable.

**`requires-python = ">=3.13"`.** Would allow the newest syntax immediately. Rejected: 3.12 is
what most contributors and most distributions currently have, and nothing in the core needs 3.13.
PEP 695 `type` statements, which the model does use, are available from 3.12.

## Consequences

- `uv sync` is the only setup step. `make check` reproduces CI exactly.
- The dependency rule is now structural: `core/pyproject.toml` lists no DPS dependencies, so
  importing outward would fail on a clean install rather than merely be wrong.
- Namespace packages carry a standing hazard: adding `src/dps/__init__.py` to any distribution
  would silently shadow the others. This is called out in `CLAUDE.md`.
- Every new package costs a `pyproject.toml` and a workspace member entry. Acceptable; the
  alternative costs architectural integrity.

## Future considerations

- The frontend will need its own toolchain (pnpm or npm workspaces). It should sit alongside the
  uv workspace rather than being wrapped by it - two ecosystems, two lockfiles, one Makefile.
- Publishing `dps-core` to PyPI needs a release workflow and a versioning policy; deferred until
  the model is stable enough for a plugin author to depend on.
- An import-linter contract would make the dependency rule visible in CI output rather than only
  at install time.
