# Product

<!-- impeccable:product-schema 1 -->

Durable product truth for Data Platform Studio. Product facts only — no visual world, no palette,
no typography, no surface strategy. Those belong in `DESIGN.md` and the surface briefs, which do
not exist yet and must not be inferred from this file.

Everything here is either confirmed by the maintainer, or sourced from the repository and marked
as such. Open decisions are recorded as open rather than resolved by guessing.

## Platform

web

## Stack

**Settled (in the codebase, not a plan):** Python 3.12+, a uv workspace of four distributions
(`dps-core`, `dps-plugin-sdk`, `dps-validation`, `dps-cli`), hatchling, ruff, strict mypy, pytest.
`dps` is a PEP 420 namespace package.

**Planned but unbuilt:** FastAPI + PostgreSQL for the backend (M6).

**Frontend: undecided, deliberately.** `README.md` describes `frontend/` as "Next.js Wizard and
Canvas" and names React Flow. The maintainer has confirmed that line is *not* a commitment — the
frontend stack is delegated to M7 and should be opened as a decision then, with an ADR, rather
than inherited as an assumption from a README table. Design work before M7 must not depend on
framework-specific behavior.

## Users

**Primary: an engineer who is competent in software but new to the data stack.** They do not know
that Kafka needs a consumer, that a warehouse needs something loading into it, or that two
components cannot both bind host port 8080. They are the person the Wizard is for, and the reason
validation is written to explain *why* rather than merely flag.

**The same person, later: an experienced practitioner.** The audience is sequenced, not split.
Someone arrives through the Wizard and grows into the Canvas as their model of the domain fills
in. This is one product at two levels of exposure over one shared model — not a beginner product
and an expert product wearing the same name.

Two consequences that outlive any redesign:

- The Wizard is the front door and the acquisition surface; the Canvas is retention for a user who
  already succeeded once. A Canvas that only makes sense to someone who already knows the stack has
  failed the primary user, and a Wizard that a growing user must abandon has failed the same person
  six months later.
- Teaching is a product function, not documentation overflow. Validation messages, remedies and
  empty states are where the beginner learns the domain.

## Product Purpose

DPS composes data platforms. A user designs an architecture — storage, streaming, processing,
transformation, scheduling, warehousing, visualization, monitoring — and DPS generates the
production-ready project from it: Docker Compose, Helm values, Terraform, dbt profiles, Airflow
DAGs, diagrams and documentation.

Success is that someone gets a coherent, runnable, explainable data platform without having
assembled the scaffolding by hand, and understands *why* it is shaped the way it is.

Open source, Apache 2.0. There is no pricing, no commercial tier, and no hosted offering — future
work must not imply any of these exist.

## Positioning

**One Canonical Project Model that nothing bypasses.** Validation, recommendation, artifact
generation and deployment are all consumers of a single immutable model. Both planned UIs are
front-ends over that same model, and the AI advisor edits the model rather than the generated
files. This is the claim a neighboring tool cannot truthfully copy without rebuilding around it —
scaffolding generators emit files and then lose the thread; DPS keeps the model as the source of
truth and re-derives everything from it.

Two supporting claims, both currently true in code:

- **Every technology is an isolated plugin, and a plugin is a directory.** Adding a technology
  never means editing the core. No Python is required — `plugins/postgres` is a manifest and a JSON
  Schema and nothing else.
- **Diagnostics explain why.** Every issue carries what is wrong, why it matters, and what to do,
  as three separate fields rather than one paragraph.

Shorthand the maintainer has used for the ambition: *Spring Initializr for data engineering*,
*Terraform Registry for data platforms*, *VS Code for data stack design*. Useful as internal
framing; not verified positioning claims, and not approved marketing copy.

## Operating Context

- **Today the product is a CLI.** `dps plugins list|show|lint` and `dps validate [FILE]`. Any
  surface designed before M6 is designing around a command line, not an application.
- **The project file is committed to git.** `dps.project.yaml` is meant to live in a repository and
  be reviewed in a pull request. It round-trips byte-stably, which exists so diffs are meaningful.
  This is why secrets are references and never values.
- **Plugins are discovered from the filesystem and from installed entry points** —
  `--plugin-path`, `./plugins/`, `~/.dps/plugins/`, `$DPS_PLUGIN_PATH`, and `dps.plugins` entry
  points. Filesystem wins, loudly; `--strict-plugins` turns shadowing into a CI failure.
- **The intended loop is design → validate → generate → deploy**, incrementally and Docker-first.
  Only the first two halves of that sentence exist.
- **The user is expected to read the generated artifacts.** Nothing is a black box; generation
  output is meant to be inspected, committed and understood.

## Capabilities and Constraints

**Built and real (M0–M3):** the Canonical Project Model with its versioned YAML format and
generated JSON Schema; the Plugin SDK with manifest, discovery and registry; the validation engine
with eleven built-in rules plus whatever plugins contribute; the `dps` CLI. 510 tests, 99% branch
coverage enforced per package.

**Not built — do not design against, do not tell a user these exist:** recommendation (M4),
artifact generation (M5), backend and persistence (M6), the Wizard (M7), the Canvas (M8),
deployment (M9), AI copilot (M10), reverse engineering (M11).

**Architectural constraints future work must respect** (each has an ADR; changing one requires a
new ADR, not a code change):

- The core imports nothing from `backend/`, `frontend/` or `plugins/`. It declares Protocols; outer
  layers implement them.
- The core never names a technology. A component's `technology` is an opaque plugin id and its
  `settings` are data the core does not read.
- The model is immutable. Editing derives a new `Project` and re-runs every invariant.
- Secrets are references, never values. `SecretRef` has no value field and must not gain one.
- Everything round-trips unchanged.

**Terminology that is load-bearing** — a UI must use these words as the model uses them:
*project*, *component*, *connection* (with a *role*), *environment*, *stack category*, *plugin*,
*technology*, *settings*, *issue* (with *severity*, *rule*, *message*, *remedy*), *validation
report*. `Issue` is deliberately one vocabulary shared by every layer.

**Explicitly undecided, recorded so future work does not invent an answer:**

- Whether a recommendation is a whole candidate `Project` or a patch (M4's open question).
- Where DPS configuration lives — which currently blocks rule suppression and severity overrides.
- Machine-readable output (`--json`), deferred until there is a consumer.
- Per-environment component overrides, which need an ADR on merge semantics.

## Brand Commitments

- **Name:** Data Platform Studio, abbreviated DPS. Confirmed and fixed.
- **Logo:** the wordmark *is* the name, set in type. There is no drawn mark, and no image asset
  exists anywhere in the repository. Typographic treatment is open for design work to propose.
- **License:** Apache 2.0.
- **`dps.dev` is a namespace, not a site.** It appears as the JSON Schema `$id` base
  (`core/src/dps/core/serialization/schema.py:22`, and both plugin settings schemas) and the
  maintainer has confirmed it is aspirational. Future work must not link to it as if it serves
  pages. The real published home is the GitHub repository. If the domain is ever registered, keeping
  those `$id`s consistent matters more than the marketing use.

**Voice — documented in the repo, not yet confirmed as binding for product surfaces.** The standard
"explain *why*, not merely that something is wrong" is written into the project's constitution,
enforced in code review, and visible in every diagnostic the CLI emits. It is a real and
consistently applied engineering standard. Whether it extends to UI copy, empty states and
onboarding as a deliberate brand voice was raised and not confirmed — treat it as a strong
precedent worth honoring, and ask before treating it as a rule.

## Evidence on Hand

Real, and available to use:

- Genuine CLI output, including the validation report format (`README.md`, `docs/validation/`).
- A committed realistic architecture: `docs/examples/minimal-lakehouse.yaml`. It legitimately
  reports nine `technology.unknown` errors, because DPS has two plugins and the example uses nine
  technologies. That is the correct answer and the test suite asserts it.
- Two reference plugins: `plugins/postgres` (manifest and schema, no Python) and `plugins/dbt`
  (the first with code).
- Nine ADRs recording every architectural decision and its alternatives.
- Module documentation for four modules, six documents each.
- Verifiable quality figures: 510 tests, 99% branch coverage, per-package floors, CI on Python
  3.12 and 3.13.

Absent, and **must not be fabricated**: users, adoption numbers, testimonials, case studies, press,
customer logos, benchmarks, performance claims, a live site, screenshots of a UI, pricing, a
commercial offering, or any claim that generation or deployment works today.

## Product Principles

1. **The model is the product.** Every surface is a view over the Canonical Project Model. The
   first question about any feature is what it adds to or reads from the model — not which UI shows
   it.
2. **Explain why, everywhere.** Diagnostics, and by strong precedent every other message, say what
   is wrong, why it matters, and what to do. Three things, kept separate, so a surface can render
   them differently.
3. **Incomplete is not invalid.** An architecture mid-design is legitimately unfinished. Only
   cycles, port conflicts, unknown technologies and invalid settings are errors; everything else
   warns. A tool that blocks on every unfinished edge is one people learn to route around.
4. **Never silent.** A plugin that fails to load, a rule that raises, a technology nothing provides
   — each is reported and named, never skipped. Failures are visible and never fatal to the run.
5. **One product, two levels.** The beginner and the practitioner are the same person at different
   times. Neither surface may be built as if the other user does not exist.

## Accessibility & Inclusion

No product-specific requirement or target standard has been established yet — recorded as open, not
as "none".

Flagged for M7/M8 because it is expensive to retrofit: a node-graph canvas is one of the harder
things to make keyboard-navigable and screen-reader-legible, and the Wizard exists precisely for
users who need more scaffolding. The accessibility target should be decided when the frontend stack
is decided, not after the Canvas is built.
