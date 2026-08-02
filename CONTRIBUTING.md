# Contributing

Thanks for your interest in DPS. Read [AGENT.md](AGENT.md) first — it is the project's
constitution and its "Current state" section tells you what actually exists today.

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer.

```bash
uv sync
```

```bash
make check
```

`make check` is exactly what CI runs. If it passes locally, CI will pass.

Optionally install the hooks so the same gate runs before each commit:

```bash
uv run pre-commit install
```

## Before you write code

**Check where your change falls in [ROADMAP.md](ROADMAP.md).** Milestones are sequenced so each
has something real to build on. Building against a milestone that has not happened is the most
common way to waste effort here.

**If it changes architecture, write the ADR first.** A module boundary, a dependency direction, a
data format, a tooling choice that constrains other contributors — all of these need a decision
record before the code, not after. Open an issue or a draft PR with just the ADR if you want to
discuss it. See [the ADR index](docs/architecture/ADR/README.md) for the required shape.

**Rules that are already settled** are listed in [CLAUDE.md](CLAUDE.md) and in AGENT.md. Changing
one of them requires a new ADR, not a code change. The two that catch people most often:

- `core/` may not import from `backend/`, `frontend/` or `plugins/`. If the core needs something
  an outer layer owns, declare a Protocol in `dps.core.ports` and implement it outside.
- The core never names a technology. Adding support for a technology means writing a plugin.

## While you write code

Standards are in [docs/architecture/11-coding-standards.md](docs/architecture/11-coding-standards.md).
The short version:

- Strict typing, absolute imports, ruff-formatted, 100 columns.
- Docstrings on public API, saying *why* rather than restating the signature.
- Errors explain what is wrong **and** why it is a problem. `dps.core.errors` is the reference.
- Small modules. If a file is collecting unrelated concepts, split it.
- Tests cover positive, negative, boundary and invalid-configuration cases. Property-based tests
  for anything with a round-trip or an invariant.

Run one test while iterating:

```bash
uv run pytest tests/unit/core/test_project.py::TestDerivations::test_with_component_revalidates
```

## Before you open a pull request

The Definition of Done is in
[docs/architecture/13-documentation-strategy.md](docs/architecture/13-documentation-strategy.md).
Documentation is part of the change, not a follow-up. Concretely:

- [ ] `make check` passes
- [ ] Module documentation created or updated
- [ ] ADR written and indexed, if architecture changed
- [ ] `CHANGELOG.md` updated
- [ ] `ROADMAP.md`, `AGENT.md`, `README.md` and `CLAUDE.md` updated if your change affects them
- [ ] No TODO without an associated issue

Never edit a generated file by hand. `docs/reference/project-model.schema.json` and
`docs/examples/minimal-lakehouse.yaml` are generated and CI-checked; change the model and run
`make schema`.

## Reporting problems

Security issues: see [SECURITY.md](SECURITY.md) — please do not open a public issue.

Everything else: open an issue with what you expected, what happened, and the smallest project
file or code snippet that reproduces it.

All participants are expected to follow the [Code of Conduct](CODE_OF_CONDUCT.md).
