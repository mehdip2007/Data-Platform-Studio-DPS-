# M5: Docker Compose Artifact Generator — Design

## Status

Approved (2026-08-08), pending implementation plan.

## Context

M1-M4 give DPS a Canonical Project Model, a plugin SDK, a validation engine and a deterministic
recommendation engine. Nothing yet turns a validated `Project` into something a user can run. M5
is the first artifact generator.

`ROADMAP.md` previously described M5 as covering Docker Compose, Helm, Terraform, dbt projects,
Airflow DAGs, docs and diagrams in one milestone. That is broader than what is actually committed
to: `docs/architecture/ADR/ADR-0006-plugin-model.md`'s Future Considerations section already pins
"M5 adds Docker Compose templates; M9 adds Helm," and `CLAUDE.md` describes deployment as
"incremental and Docker-first." This design scopes M5 to **Docker Compose only**, and corrects the
ROADMAP wording to match as part of implementation.

The manifest already reserves what M5 needs: `plugin.yaml`'s `templates` field
(`target -> path`, path-confined, parsed since M2) and the precedent
`templates.docker-compose` / `templates.helm` naming from ADR-0006. No manifest format change is
required to start M5.

## Goals

- A new `dps-generation` workspace package that renders a validated `Project` to a single
  `docker-compose.yml`.
- A plugin-facing template contract narrow enough that adding a second target (`helm`, M9) is "add
  a manifest field and a template," not a redesign.
- Consistency with the package topology M3/M4 already established: the engine depends on
  `dps-core` only, never `dps-plugin-sdk` directly.

## Non-goals (this milestone)

- Any target other than `docker-compose` (Helm, Terraform, dbt profiles, Airflow DAGs, diagrams,
  docs generation are future milestones, not M5).
- Careful output-directory handling: diffing against previous output, refusing to clobber files
  DPS didn't create, a `--force` flag. M5 always overwrites the output directory wholesale.
  Deliberately deferred — see Future Work.
- A `--force` bypass for generating from a project with outstanding validation errors.

## Decision

### Package and dependency shape

```
dps-generation (M5)   the artifact-generation engine   depends on dps-core ONLY
```

Mirrors `dps-validation` and `dps-recommendation`. The engine never imports `dps-plugin-sdk`; it
depends on a new port instead, for the same reason `TechnologyCatalog` exists: core must not learn
what a template is (ADR-0006), and the engine must be testable without constructing a `Registry`
or real plugin directories.

### The `TemplateProvider` port

New module: `dps.core.ports.templates`.

```python
@runtime_checkable
class TemplateProvider(Protocol):
    def template_for(self, technology: str, target: str) -> str | None:
        """Return the raw Jinja2 source for a technology's template at a target, or None."""
        ...


class PermissiveTemplateProvider:
    """Knows no templates. The default until a registry is wired in."""

    def template_for(self, technology: str, target: str) -> str | None:
        return None
```

`Registry` (in `dps-plugin-sdk`) implements it structurally, alongside `SettingsSchemaResolver`,
`TechnologyCatalog` and `ComponentRuleProvider`: reads `manifest.templates[target]`, resolves the
path via `manifest.resolve_path` (already confined, already tested), reads and returns the file
text. A missing `target` key or absent template file both return `None` — "this plugin has no
opinion about this target" and "the file is missing" are treated the same at this seam; the
generator engine is what turns "no template" into a reported problem, not the port.

### Template contract

A plugin's `templates.docker-compose` template renders a **single Jinja2 context**:

```
component:
  id: str
  technology: str
  version: str | None
  display_name: str
  settings: Mapping[str, object]   # opaque, plugin's own settings
```

into a YAML mapping — the technology-specific part of one Compose service: `image`, `command`,
`environment` (derived from `settings`), and anything else that only the plugin can know. The
template must **not** set `ports`, `volumes`, `depends_on`, or `deploy.resources` — those keys are
owned by the engine and are unconditionally overwritten if a template fragment sets them, so a
plugin author who tries gets a silently-wrong result now and a documented rule to blame later
rather than an ambiguous merge.

This split exists because `Component`'s structural fields already carry enough to render those
keys for *any* technology without the plugin's help — see `core/src/dps/core/model/resources.py`:
"Generators translate outward from these types; nothing translates inward." Only the fields the
core cannot interpret (`settings`, and the image/command choice) need a plugin's input at all.

### Composition algorithm

For each `Component` in the project, in `Project.graph.topological_order()`:

1. Look up `template_for(component.technology, "docker-compose")`. `None` → record a
   `GenerationProblem` ("no docker-compose template for technology X"), skip the component,
   continue with the rest.
2. Render the Jinja2 template with the `component` context. A Jinja2 error (`TemplateError`) or a
   YAML-parse failure of the rendered text → record a `GenerationProblem`, skip the component.
3. Merge in engine-owned keys onto the parsed fragment:
   - `ports`: one entry per `PortBinding`, `"{host_port}:{container_port}/{protocol}"` when
     `host_port` is set, else `"{container_port}/{protocol}"`.
   - `volumes`: one entry per `Volume`, `"{component.id}-{volume.name}:{mount_path}"` for
     `persistent=True`; a top-level named-volume entry is added for each. `persistent=False`
     volumes become an anonymous Compose volume (mount path only, no top-level entry).
   - `environment`: one `KEY=${KEY}` placeholder per `SecretRef`, appended to (not replacing) any
     `environment` the template set from `settings`.
   - `deploy.resources.limits`: `cpus`/`memory` when `ResourceRequest.cpu`/`memory_mb` are set;
     omitted entirely when both are `None`, matching the model's own "unspecified means the
     runtime decides" semantics. `replicas` maps to `deploy.replicas` when `> 1`.
   - `depends_on`: every `Connection` where this component is `source` contributes its `target` —
     "source uses target" (`connection.py`'s own docstring) means target must be up first,
     regardless of `role`. A `target` that was itself skipped (step 1/2) is dropped from
     `depends_on` rather than left dangling — Compose refuses a `depends_on` entry naming a
     service that doesn't exist, so this filtering happens as a final pass once every component
     has been resolved, and the dropped dependency is folded into the existing
     `GenerationProblem` for the missing/broken target rather than raising a second one.
4. Assemble `services.<component.id>` from the merged mapping. All components share one Compose
   network (`<project.name>-net` or similar), added to every service and declared once at the top
   level. No per-connection network segmentation in M5 — everything is one flat network, which is
   the honest default for "developer's local Compose stack" and matches "start dumb."

### Report shape

```python
@dataclass(frozen=True, slots=True)
class GenerationProblem:
    component_id: str | None   # None for a project-level problem
    message: str


@dataclass(frozen=True, slots=True)
class GenerationReport:
    artifacts: Mapping[str, str]           # relative path -> rendered file content
    problems: tuple[GenerationProblem, ...]
```

`artifacts` is a mapping rather than a single string so a second file (a `.env.example` listing
every `SecretRef` placeholder, say) is an additive change later, not a shape change. `Generator`
never raises for a per-component problem — same posture as `RecommendationReport.failures`: one
bad plugin does not stop generation for the rest of the project.

### Validation gate

`dps generate` runs `Validator().validate(project)` before generating. Any issue with
`severity is Severity.ERROR` blocks generation; the CLI reports the errors and points at
`dps validate` / `dps recommend`, same as how the M4 CLI already surfaces validation output.
Warnings do not block — an incomplete-but-not-broken architecture can still be generated, echoing
`ROADMAP.md`'s existing "recommendation is not a hard dependency" language. No `--force` bypass in
M5; add one later only if this proves too strict in practice.

### CLI surface

```
dps generate PROJECT -o DIR
```

Writes `DIR/docker-compose.yml` (and whatever `artifacts` contains). `DIR` is created if absent.
Existing contents of `DIR` are **not** inspected — this is the "start dumb" instruction: DPS
overwrites what it generates and takes no position on anything else already in `DIR`. Exit code 0
with problems reported to stderr when some components were skipped but at least one artifact was
produced; exit code 1 when validation errors blocked generation entirely, or when every component
was skipped and no artifact was produced at all — following the exit-code convention
`dps validate`/`dps recommend` already use.

### Testing

- `dps-generation` unit tests use a `FakeTemplateProvider` (a two-line dict-backed fake), the same
  shape as `FakeCatalog` in `tests/unit/recommendation/builders.py`. No filesystem, no
  `plugin.yaml`.
- CLI tests build real plugin directories with real `.j2` templates on `tmp_path`, the same shape
  as the existing `plugins_for` fixture in `tests/unit/cli/test_validate.py`.
- `plugins/postgres/` gains a real `templates/docker-compose.yml.j2` — the reference example that
  plays the same role `postgres/schemas/settings.json` already plays for the settings-schema
  contract.

### Documentation and ADR obligations

- `docs/architecture/ADR/ADR-0011-artifact-generation.md`: the `TemplateProvider` port, the
  template/engine composition split, the overwrite-wholesale decision and why it's deferred
  hardening rather than an oversight. Added to `docs/architecture/ADR/README.md` in the same
  commit.
- `docs/generation/`: the standard six documents (`overview.md`, `architecture.md`, `api.md`,
  `sequence.md`, `limitations.md`, `future-work.md`), matching `docs/recommendation/`.
- `ROADMAP.md`: M5 scope corrected to Docker Compose only; Helm/Terraform/dbt-projects/DAGs text
  moved to the milestones that actually own them (M9 for Helm per ADR-0006; the others are
  unscheduled and should say so rather than imply M5 covers them).
- `AGENT.md`, `README.md`, `CHANGELOG.md`, `HANDOFF.md`: updated on completion, per standing
  project convention and this session's explicit instruction.

## Alternatives considered

**`dps-generation` depends on `dps-plugin-sdk` directly, no `TemplateProvider` port.** Simpler,
less code. Rejected: breaks the package-topology precedent ADR-0006 states outright
("`dps-validation`/`dps-recommendation` depend on `dps-core` ONLY... this is what makes the
`TechnologyCatalog` port necessary rather than ceremonial"), and makes every engine-level test pay
the cost of a real `Registry` and on-disk plugin fixtures instead of a two-line fake.

**Plugin template renders the whole service block, including ports/volumes/depends_on.** Gives
plugin authors full control. Rejected: duplicates the same Compose-syntax translation logic across
every plugin, contradicts the model's own stated intent ("generators translate outward from these
types; nothing translates inward"), and risks a plugin silently misrendering a host-port or
duplicating a `depends_on` the engine could have derived correctly from the graph every time.

**Diff-aware output writing in M5** (skip unchanged files, warn on foreign files in the output
directory). More production-ready. Rejected for M5 per explicit instruction: start dumb, hardening
is real future work but not this milestone's job — recorded in `future-work.md` and the ADR so it
is not forgotten, not merely dropped.

**A `--force` flag to generate past validation errors.** Gives an escape hatch. Rejected for M5:
no evidence yet that the validation gate is too strict in practice; adding the flag speculatively
is exactly the kind of complexity YAGNI warns against. Revisit if real usage shows it's needed.

## Consequences

- Adding Helm in M9 is additive: a new `templates.helm` manifest key (no manifest version bump,
  per ADR-0006's own versioning rule), a second template per plugin, and `Generator.generate`
  taking `target="helm"` — the composition algorithm, port, and report shape do not change.
- Plugin authors who want Compose support write one small Jinja2 fragment, not a full Compose
  service block; the boilerplate (ports, volumes, secrets-as-env, depends_on, resource limits)
  is never duplicated per plugin.
- `docs/examples/minimal-lakehouse.yaml` becomes generatable as a smoke test once its components'
  plugins (or reference plugins standing in for them) declare `docker-compose` templates.
- The "overwrite wholesale" behavior means `dps generate` is not yet safe to run against a
  directory containing hand-edited Compose overrides. This is a known, documented limitation, not
  a silent gap.

## Future considerations

- Diff-aware, non-destructive output writing (skip unchanged, warn on foreign files, `--force` to
  override) — the natural point to revisit is M9, when Helm and a real deployment story make
  "regenerate against a live stack" a real scenario rather than a hypothetical one.
- A `--force` flag to generate despite validation errors, if real usage shows the current hard
  gate is too strict.
- Per-connection network segmentation (rather than one flat network) if a real architecture needs
  network isolation between layers.
- `.env.example` generation alongside `docker-compose.yml`, once `artifacts` being a mapping makes
  it a small addition rather than a shape change.
