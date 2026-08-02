# Documentation Strategy

Documentation is part of the Definition of Done, not a follow-up. The failure mode this exists to
prevent is a project with thousands of commits and no explanation of any of them.

## Definition of Done

A task is complete only when all of the following hold.

**Code**

- [ ] Requirements documented
- [ ] Architecture documented
- [ ] ADR written if architecture changed, and added to the ADR index in the same commit
- [ ] Implemented
- [ ] `make check` passes - format, lint, strict type check, tests, schema drift
- [ ] Integration tests pass; end-to-end tests pass where applicable
- [ ] No TODO left without an associated issue
- [ ] Self-reviewed, and human-reviewed where a reviewer is available

**Documentation**

- [ ] Module documentation created or updated (the six files below)
- [ ] API documentation updated if the public surface changed
- [ ] `CHANGELOG.md` updated
- [ ] `ROADMAP.md` updated
- [ ] `AGENT.md` updated - completed modules, current phase, technical debt, architecture version
- [ ] `README.md` updated if commands or the quickstart changed
- [ ] `CLAUDE.md` updated if a working convention changed

**Deployment**

- [ ] The module runs in the current stage. For a library milestone this means it installs from a
      clean checkout and its example works; for a service it means it starts and serves.

## Every module gets six documents

Under `docs/<module>/`:

| File | Answers |
|---|---|
| `overview.md` | What is this, and how do I use it? Starts with a working example. |
| `architecture.md` | How is it built, and why that way? |
| `api.md` | What is the public surface? |
| `sequence.md` | How does it behave over time, and where does the next milestone plug in? |
| `limitations.md` | What does it deliberately not do, and what can it not do? |
| `future-work.md` | What comes next, and what is each item waiting on? |

`docs/project-model/` is the worked example.

Two rules that make these worth reading:

- **`limitations.md` distinguishes choices from defects.** They need different responses, and a
  reader who cannot tell them apart will "fix" a deliberate decision.
- **`future-work.md` says what each item is waiting on.** Several things are cheap to write and
  expensive to write early; "waiting on a concrete consumer" is a real answer.

## Living documents

These are updated at every milestone and must never go stale:

| File | Purpose |
|---|---|
| `README.md` | What DPS is, how to run it, what actually exists today |
| `AGENT.md` | The constitution and the current state - the fastest context recovery |
| `CLAUDE.md` | Working conventions and settled rules for AI contributors |
| `ROADMAP.md` | Milestones, what is done, what is next, what is deferred and why |
| `CHANGELOG.md` | Keep a Changelog format, semantic versioning |
| `docs/architecture/ADR/README.md` | The index of every decision |

A stale document is worse than a missing one, because it is believed. If a change makes a document
wrong, fixing it is part of that change.

## Architecture Decision Records

Any structural decision gets an ADR: a module boundary, a dependency direction, a data format that
outlives a release, a tooling choice that constrains contributors.

Shape, in order: **Status** (with a date), **Context**, **Decision**, **Alternatives considered**,
**Consequences**, **Future considerations**.

Two things separate a real ADR from a note:

- **Alternatives with reasons they lost.** Without them, a future reader cannot tell whether the
  option they are about to propose was already rejected.
- **Consequences including the costs.** An ADR that lists only benefits is not being honest, and
  the costs are what a future reader most needs to know.

Superseding an ADR means writing a new one and marking the old one superseded. Never edit a
decision away — the record of what was believed, and why, is the point.

## Generated documentation

Some documentation is generated and committed: `docs/reference/project-model.schema.json` from the
model, and `docs/examples/minimal-lakehouse.yaml` from the codec. Both are checked by CI, because
a published artefact that has quietly fallen behind the code is worse than not publishing one.

Edit the source and regenerate. Never edit a generated file by hand.
