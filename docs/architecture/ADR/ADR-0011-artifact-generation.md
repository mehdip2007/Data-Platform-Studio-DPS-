# ADR-0011: Artifact generation

## Status

Accepted (2026-08-08, M5).

## Context

The Canonical Project Model (ADR-0003) is the single source of truth for a data platform. Until M5
it has been read by validation (M3) and recommendation (M4) but never turned into something a
machine can run. "Generate" is the milestone where the model becomes deployment artifacts, and it
is the first milestone whose output is a *file a user executes*, not a report a user reads.

Three questions had to be answered before a line of the generator was written.

1. **How wide is M5?** The charter and the original ROADMAP named Docker Compose, Helm, Terraform,
   dbt profiles, Airflow DAGs, diagrams and documentation as "generation targets." Shipping all of
   them in one milestone is the same mistake as shipping all five data domains at once (the proof
   stack phases them). Docker Compose is the only target that is independently runnable, locally
   testable, and the one a solo developer can deliver without a cluster; everything else depends on
   infrastructure or on targets that do not exist yet. M5 is Docker Compose only.

2. **Where does the generator live, and what may it import?** The generator needs to read the model
   and ask a plugin for its technology-specific fragment. That is two dependencies: the core and a
   way to reach the plugin. Validation established that a consumer of the model lives in its own
   package depending on `dps-core` only, reaching plugins through a port. The same rule applies
   here, or the seam M2 and M3 built exists for nothing.

3. **Who owns which keys in the generated output?** A Docker Compose service has two kinds of
   fields. Some are technology-specific (`image`, `command`, technology-specific environment
   variables); some are structural and belong to the model (`ports`, `volumes`, resource limits,
   startup ordering, secret references). If the plugin template renders the whole service block, it
   can silently contradict the model - bind a port the model does not declare, or omit a volume the
   model requires. The split between plugin-owned and engine-owned had to be decided before any
   template was written.

## Decision

1. **M5 renders exactly one target: Docker Compose.** The CLI surface is
   `dps generate PROJECT -o DIR`. Helm is M9; Terraform, dbt profiles, DAGs and diagrams are later
   still. Adding a target later is a new manifest key (`templates.helm`) and a new plugin template,
   not a redesign of the generator.

2. **The generator is its own package, `dps-generation`, depending on `dps-core` only.** It reaches
   the plugin world through a new port, `TemplateProvider`, in `dps.core.ports.templates`. The
   `Registry` implements it structurally, the same way it implements `SettingsSchemaResolver`,
   `TechnologyCatalog`, and `ComponentRuleProvider`. The generator never imports the SDK.

3. **A plugin template renders only the technology-specific fragment.** The engine owns the
   structural fields and merges them into every service, silently overwriting anything a template
   sets under those keys. The split:

   | Plugin-owned (the template may set) | Engine-owned (the engine sets, overwrites) |
   |---|---|
   | `image` | `ports` |
   | `command` | `volumes` |
   | `environment` (technology-specific entries) | `environment` (secret placeholders, appended) |
   | | `deploy.resources` (cpu, memory, replicas) |
   | | `depends_on` (from the project graph's topological order) |

   A plugin that tries to set `ports` or `volumes` finds its values replaced. That is deliberate:
   the model is the source of truth for structural facts, and a template that disagrees with the
   model is wrong by definition.

4. **Output writing is wholesale overwrite.** `dps generate` writes every artifact into `-o DIR`,
   creating the directory if it does not exist and overwriting existing files without inspection.
   There is no diffing, no `--force` flag, and no refusal to overwrite unknown files. The output
   directory is a generated artifact, not a workspace; treating it as anything else is a deferred
   hardening concern, not an M5 one.

5. **Generation is gated on validation.** `dps generate` validates the project first and refuses to
   generate if the `Validator` reports errors. Warnings do not block generation. There is no
   `--force` bypass; if the project has errors, the fix is to fix the project, not to bypass the
   gate that says the output would be broken.

## Alternatives considered

**A direct `dps-plugin-sdk` dependency.** The generator could import `Registry` directly. Rejected:
it would make the generator the second place (after `dps-cli`) that reaches into the plugin world
by concrete type rather than through a port, and it would couple the generator to the SDK's release
cycle. The `TemplateProvider` port costs one Protocol and one `Registry` method.

**The plugin template renders the whole service block.** Maximal plugin flexibility. Rejected: it
allows a template to contradict the model on structural facts (ports, volumes, resources). The
model is the source of truth; the template is the technology-specific decoration. The engine-owned
merge is the enforcement of that principle.

**Diff-aware output.** Only write files whose content changed, or refuse to overwrite files the
generator did not produce. Rejected for M5: it requires a manifest of what the generator owns, a
strategy for unknown files, and a `--force` flag, all of which are hardening for a use case
(generation into a populated directory) that does not exist yet. Wholesale overwrite is simpler and
honest about what the output directory is.

**A `--force` bypass for the validation gate.** Rejected: the gate exists because a project with
validation errors produces broken output. A bypass is a request to ship something the system has
already said is wrong. The right escape hatch is `--warnings-as-errors` going the other way
(stricter), not a laxer gate.

## Consequences

- The model is the source of truth for structural facts, enforced by the engine-owned merge. A
  plugin that tries to set `ports` or `volumes` is silently corrected, not warned; the template
  author's remedy is to stop setting them.
- `dps-generation` has a direct dependency on Jinja2 and PyYAML. Both are first-time dependencies
  for a DPS package outside the core; Jinja2 is the rendering engine, PyYAML parses the rendered
  fragment into a mapping before the merge. Neither leaks into `dps-core`.
- The output directory is disposable. A user who wants to keep generated files alongside
  hand-edited ones needs to copy them out, because the next `dps generate` overwrites
  unconditionally. That is the price of simplicity in M5.
- The `TemplateProvider` port is the fourth port the `Registry` implements structurally. Its shape
  (`template_for(technology, target) -> str | None`) is narrow: the generator asks for a template
  by technology and target name, and the registry returns the rendered-source text or `None`.
- One bad plugin template becomes a `GenerationProblem`, not an exception. The generator isolates
  rendering failures the same way the validation engine isolates rule failures: a component whose
  template raises is reported and skipped, and the rest of the run continues. Dangling
  `depends_on` entries (pointing at a skipped component) are dropped from the output so Docker
  Compose does not reject the file.
- Persistent volume names are prefixed with the component id (`db-pgdata`, not `pgdata`), so two
  components using the same volume name do not collide at the Compose top level.

## Future considerations

- **Diff-aware output and `--force`.** When users generate into a directory they also manage by
  hand (e.g. a repo with both generated Compose and hand-written overrides), wholesale overwrite
  becomes hostile. The deferred solution is a manifest of generator-owned paths and a refusal to
  overwrite anything else, with `--force` for the explicit override case. This is an M9-or-on-demand
  concern.
- **Per-connection network segmentation.** M5 uses one flat Compose network for all services. A
  project that models network isolation (a DMZ zone, a separate streaming backbone) needs
  per-connection networks, which is a model question (does a `Connection` carry a network?) before
  it is a generator question.
- **`.env.example` generation.** Secret references become `KEY=${KEY}` placeholders in the service
  environment. A companion `.env.example` listing every key the generated Compose expects would
  close the loop, but it is a convenience, not a correctness gap.
- **Additional targets (Helm, Terraform, dbt profiles, DAGs).** Each is a new `templates.<target>`
  manifest key, a new plugin template, and a new rendering pass in the generator. The architecture
  does not change; the engine-owned fields per target differ (Helm has no `depends_on`; a dbt
  profile has no `ports`).
