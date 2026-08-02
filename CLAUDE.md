# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository state

Milestone **M1 is complete**. `core/` contains a real, tested implementation: the Canonical Project Model, published as the `dps-core` distribution exposing the namespace package `dps.core`. Everything else is still empty — `backend/`, `frontend/`, `plugins/`, `templates/`, `deployments/` — and those milestones have not happened. Do not build against them, and do not tell the user they exist.

Most files under `docs/architecture/` are still one- or two-line stubs. The exceptions are `04-project-model.md` and the ADRs, which are real. Treat the remaining stubs as a table of contents for decisions still to be made, and expect to write an ADR (or ask) rather than infer a specification that was never written down.

## Commands

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12+.

```bash
uv sync
```

```bash
make check
```

`make check` is exactly what CI runs: `ruff format --check`, `ruff check`, `mypy` (strict), `pytest` with branch coverage, and a check that the committed JSON Schema still matches the model.

Individual targets: `make format`, `make lint`, `make typecheck`, `make test`, `make schema`.

Run a single test:

```bash
uv run pytest tests/unit/core/test_project.py::TestDerivations::test_with_component_revalidates
```

Run one file: `uv run pytest tests/unit/core/test_graph.py -v`

**Formatting is `ruff format`. `black` is not used**, despite the charter naming both — running two formatters over the same files is a standing source of CI churn. This is recorded in ADR-0005; do not reintroduce black.

## Architecture

The pipeline the whole system is organized around:

```
UI -> API -> Core -> Project Model -> Validation -> Recommendation -> Artifact Generator -> Deployment
```

The load-bearing idea is the **Canonical Project Model**: a single source of truth that every generator reads from. Validation, recommendation, artifact generation and deployment are all consumers of it, and the two planned UIs (Wizard and Canvas) are two front-ends over the same model. When adding a feature, the question to answer first is what it adds to or reads from the project model — not which UI surfaces it.

Each supported technology is an **isolated plugin** carrying its own metadata, templates, validation rules and docs, so adding a technology never means editing the core. Artifact generation will be Jinja2-based; deployment is incremental and Docker-first; the recommendation engine is planned as a hybrid of AI and deterministic rules.

### Rules that are settled and must not be violated

Each is recorded in an ADR. Changing any of them requires a new ADR, not a code change.

1. **`core/` imports nothing from `backend/`, `frontend/` or `plugins/`.** Where the core needs something an outer layer owns, it declares a `typing.Protocol` in `dps.core.ports` and the outer layer implements it. (ADR-0001)
2. **The core never names a technology.** `Component.technology` is a plugin id the core does not interpret; `Component.settings` is data the core does not read. Its schema belongs to the owning plugin, reached through `SettingsSchemaResolver`. (ADR-0003)
3. **The model is immutable.** Editing derives a new `Project` through a `with_*` method, which re-runs every invariant. Never add a mutating method or a setter.
4. **Secrets are references, never values.** `SecretRef` has no value field and must not gain one — a project file is meant to be committed.
5. **Derived data is derived.** `Project.graph` is rebuilt on each access. Do not cache topology onto the model.
6. **Everything round-trips.** Anything the model accepts must survive a project-file round-trip unchanged. Enforced by a hypothesis property test. This is why the model rejects control characters that YAML would silently rewrite. (ADR-0004)
7. **`dps` is a PEP 420 namespace package.** There is deliberately no `core/src/dps/__init__.py`. Adding one would silently shadow every future `dps.*` distribution. (ADR-0002)

### Where things live

```
core/src/dps/core/
├── errors.py            every error, each explaining *why*
├── model/               base, primitives, enums, resources, secrets,
│                        component, connection, environment, project, graph
├── ports/               Protocols the outer layers implement
└── serialization/       codec (YAML/JSON), schema (JSON Schema), migrations
```

Import from `dps.core.model` and `dps.core.serialization` — the module split keeps files reviewable, but the package boundaries are the API.

Files are kept small on purpose (no god modules). A new concept gets a new module.

## Working conventions

`AGENT.md` is the project's constitution and takes precedence over general habits. Read it first; its "Current state" section is the fastest way to recover context on what exists.

- **Documentation-first.** Design and document before implementing. Definition of Done includes documentation, tests and review — not just working code. Every milestone updates `README.md`, `ROADMAP.md`, `CHANGELOG.md` and `AGENT.md`.
- **Every module gets six documents** under `docs/<module>/`: `overview.md`, `architecture.md`, `api.md`, `sequence.md`, `limitations.md`, `future-work.md`. See `docs/project-model/` for the worked example.
- **ADR required for architecture changes.** New file in `docs/architecture/ADR/` named `ADR-NNNN-slug.md`, following the Status / Context / Decision / Alternatives considered / Consequences / Future considerations shape, and added to the ADR `README.md` index in the same commit. Superseding an ADR means writing a new one, never editing the old.
- **Errors explain why.** Every error in `dps.core.errors` carries structured attributes and a message that says what went wrong *and* why it is a problem. Match that standard.

`ROADMAP.md` sequences M0 through M11 and records which are done. Check where a request falls before building something that depends on a milestone that has not happened yet. M2 (Plugin SDK) is next, and it has an open ADR-worthy question: how a plugin declares its settings schema.

## Housekeeping

`.gitignore` ignores `/HEAD`, `/config`, `/description`, `/hooks/`, `/info/`, `/logs/`, `/objects/`, and `/refs/` at the repo root. These are Git internals that were once dumped into the working tree; the entries exist to prevent a copy of `.git`'s contents from being committed at the root again. If files with those names appear at the repo root, they are almost certainly that mistake recurring — do not "un-ignore" them, and do not add real project files at those paths.

`docs/reference/project-model.schema.json` and `docs/examples/minimal-lakehouse.yaml` are generated but committed. Both are checked by tests, so edit the model and regenerate rather than editing them by hand.
