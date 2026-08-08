# Artifact Generator - Future Work

Ordered by what unblocks the most.

## Next milestone (M9 - Deployment)

### Incremental and diff-aware output

When users generate into a directory they also manage by hand (a repo with generated Compose
alongside hand-written overrides), wholesale overwrite becomes hostile. The solution is a manifest
of generator-owned paths and a refusal to overwrite anything else, with `--force` for the explicit
override case.

**Waits on:** M9 (Deployment), which is the first milestone where generated output is managed
alongside other files rather than treated as disposable.

### Per-connection network segmentation

A project that models network isolation needs per-connection networks in the generated Compose.
This requires a model change first: does a `Connection` carry a network attribute?

**Waits on:** A model decision on whether connections carry network metadata.

## Soon after

### `.env.example` generation

A companion file listing every secret key the generated Compose expects, so a user knows what to
set without reading the YAML. A convenience, not a correctness gap.

**Waits on:** Nothing; a self-contained enhancement.

### Additional targets (Helm, Terraform, dbt profiles, DAGs)

Each target is a new `templates.<target>` manifest key, a new plugin template, and a new rendering
pass. The engine-owned fields differ per target (Helm has no `depends_on`; a dbt profile has no
`ports`). The architecture does not change.

**Waits on:** The milestone that needs each target (M9 for Helm, later for the rest).

### Healthcheck synthesis

Docker Compose `healthcheck` blocks, derived from the plugin's declared health check (a manifest
field that does not exist yet). Letting a plugin declare "run `pg_isready` on port 5432" closes
the gap between "container started" and "container is ready."

**Waits on:** A model decision on whether `Component` carries health-check metadata, or whether
it is purely plugin-owned.

## Later

### Template validation at load time

A plugin template that renders a mapping under `environment` (instead of a sequence of `KEY=value`
strings) is not caught until generation time. Validating the rendered fragment's shape against the
engine's expectations at plugin-load time would catch it earlier.

**Waits on:** Demand from more than one plugin author; the one template today (postgres) is
correct.

### Multi-document output

A project that generates both Docker Compose and a Makefile (or an env file) needs the engine to
produce multiple artifacts from one run. The `GenerationReport.artifacts` mapping already supports
multiple entries; the engine just only populates one today.

**Waits on:** A second target that justifies it.

## Explicitly not planned

- **The generator will never edit files by name.** Wholesale overwrite is the M5 posture; the
  future diff-aware mode refuses unknown files, it does not merge into them. Editing a specific
  file by name is a deployment concern (M9), not a generation concern.
  See [ADR-0011](../architecture/ADR/ADR-0011-artifact-generation.md).
- **The generator will not interpret settings.** Settings are opaque to the core (ADR-0003) and
  to the generator. A plugin template decides how to render them; the engine passes them through
  as-is. The generator learning that `max_connections` means something would violate the
  dependency rule.
