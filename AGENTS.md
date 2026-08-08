# AGENTS.md — ZCode Agent Workspace Instructions

## Project identity

**Data Platform Studio (DPS)** — an open-source platform composer for data infrastructure.
Users design a data architecture in YAML; DPS generates production-ready artifacts
(Docker Compose, Helm, Terraform, dbt profiles, Airflow DAGs, diagrams).

**Current version:** 0.2.0 — M1 (Canonical Project Model) complete. Only `core/` has code.
All other top-level dirs (`backend/`, `frontend/`, `plugins/`, `templates/`, `deployments/`)
are empty placeholders for future milestones. Do not build against them.

## Must-read files before editing

| Priority | File | Why |
|----------|------|-----|
| 1 | `AGENT.md` | Project constitution — current state, settled rules, dev loop, Definition of Done |
| 2 | `docs/architecture/ADR/` | Architecture Decision Records — each settled rule has an ADR |
| 3 | `ROADMAP.md` | Milestone sequence (M0–M11) with status — check before adding features |

## Commands

```bash
uv sync                          # Install dependencies
make check                       # Exactly what CI runs (lint + typecheck + test + schema drift)
make format                      # Auto-fix formatting and lint
make lint                        # Check only (no rewrite)
make typecheck                   # mypy strict mode
make test                        # pytest with branch coverage (90% floor)
make schema                      # Regenerate committed JSON Schema
uv run pytest tests/unit/core/test_project.py::TestClass::test_method  # Single test
```

## Architecture

Clean Architecture pipeline: `UI → API → Core → Project Model → Validation → Recommendation → Artifact Generator → Deployment`

Dependencies point **inward**. `core/` imports nothing from outer layers.

### Settled rules (each backed by an ADR — do not violate without a new ADR)

1. **`core/` imports nothing from `backend/`, `frontend/`, or `plugins/`.** Use `typing.Protocol` in `dps.core.ports` as seams. (ADR-0001)
2. **Core never names a technology.** `Component.technology` is a plugin reference; `Component.settings` is opaque to core. (ADR-0003)
3. **Model is immutable.** Use `with_*` derivation methods which re-run all invariants. No mutating methods or setters.
4. **Secrets are references, never values.** `SecretRef` has no value field; it must not gain one.
5. **Derived data is derived.** `Project.graph` is rebuilt on each access — never cache topology.
6. **Everything round-trips.** YAML/JSON round-trip must be lossless. Enforced by hypothesis property tests. (ADR-0004)
7. **PEP 420 namespace package.** No `dps/__init__.py` at root — adding one shadows future distributions. (ADR-0002)
8. **`ruff format` only.** `black` is not used. (ADR-0005)

## Source layout

```
core/src/dps/core/
├── __init__.py            Re-exports all public types
├── py.typed               PEP 561 marker
├── errors.py              14 error classes — each explains *why*
├── model/                 Domain types: base, primitives, enums, component,
│                           connection, environment, project (aggregate root), graph, resources, secrets
├── ports/                 Protocols outer layers implement (currently SettingsSchemaResolver)
└── serialization/         YAML/JSON codec, JSON Schema generation, schema migrations
```

Import from `dps.core.model` and `dps.core.serialization` — the module split is for reviewability;
the package boundaries are the public API.

## Coding conventions

- **Python ≥ 3.12**, formatted with `ruff format` (line-length 100)
- **Strict mypy** with pydantic plugin — all code must pass `make typecheck`
- **Google-style docstrings** (enforced by ruff pydocstyle `D` rules)
- **No relative imports** (enforced by `flake8-tidy-imports`)
- **No commented-out code** (enforced by `eradicate` / `ERA` rule)
- **Errors are first-class** — structured attributes, messages that say what and why
- **Files stay small** — a new concept gets a new module; no god modules
- **Tests:** unit (`tests/unit/core/`), property (`tests/property/`), integration (`tests/integration/`)
- **Test markers:** `@pytest.mark.integration` for cross-module tests
- **Coverage:** 90% branch floor on `dps.core`

## Known gotchas

- `docs/reference/project-model.schema.json` and `docs/examples/minimal-lakehouse.yaml` are **generated but committed**. Edit the model and run `make schema`, never hand-edit these files.
- Several files under `docs/architecture/` are **one-line stubs** (table of contents for future decisions). The ADRs and `docs/project-model/` are the real docs.
- `.gitignore` has entries for Git internals (`/HEAD`, `/refs/`, `/objects/`, etc.) that were once accidentally dumped into the working tree. If files with those names appear at root, they are that mistake recurring — do not un-ignore them.
- `AGENT copy.md` at root is a stray duplicate — ignore it.

## Development loop

Plan → Design → Document → Implement → Lint → Type Check → Unit Test → Integration Test →
Refactor → Update Docs → Update ADR → Update ROADMAP/CHANGELOG/AGENT.md → Deploy milestone → Review

Never skip a stage. Build one module at a time.

## Definition of Done

`make check` passes AND all documentation obligations are met: requirements documented, ADR written if architecture changed, module docs under `docs/<module>/` (overview, architecture, api, sequence, limitations, future-work), CHANGELOG/ROADMAP/AGENT.md updated, no TODOs without an associated issue.
