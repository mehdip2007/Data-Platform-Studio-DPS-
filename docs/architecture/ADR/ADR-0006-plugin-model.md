# ADR-0006: Plugin discovery, manifest, and capability model

## Status

Accepted (2026-08-05, M2).

## Context

M1 left the core with one deliberate gap: `dps.core.ports.settings_schema.SettingsSchemaResolver`
exists and `PermissiveSettingsResolver` stands in for it, but nothing *supplies* a real resolver.
M2 is the plugin SDK that fills that gap. Before any plugin can be written, four things have to be
settled, because they are the contract plugin authors code against and the most expensive thing in
the milestone to change later.

1. **How does DPS find a plugin?** The plugin is the unit of extensibility - every supported
   technology is one - and discovery determines what "install a plugin" means to an author and to
   a user.
2. **What is a plugin, on disk?** The manifest is the authors' contract. It has to carry enough for
   validation (M3), recommendation (M4), artifact generation (M5) and deployment (M9) without being
   re-designed at each of those milestones.
3. **What may the core know about a plugin?** ADR-0001 forbids the core from importing a plugin.
   But the recommendation engine (M4) reads a plugin's *profile* (the OLTP/OLAP hint from
   [ADR-0007](ADR-0007-data-quality-category.md) and the discovery session behind it). The line
   between "core knows this" and "core does not" had to be drawn explicitly, because drawing it
   wrong in either direction is expensive: too much and core absorbs downstream's union; too little
   and recommendation has no clean seam.
4. **When can a plugin run code?** A purely declarative plugin (JSON Schema + templates) covers most
   of what is wanted, but not all. The escape hatch and its boundary had to be named, not left to
   chance.

Two prior commitments bear on this. ADR-0002 stated that "third-party plugins will be discovered
through entry points (M2)". This ADR broadens that to entry points **and** filesystem discovery -
a deliberate change, recorded here rather than made silently. ADR-0001's dependency rule applies
unchanged: the core still imports no plugin.

## Decision

### One plugin definition, two locations, behind one Protocol

A plugin is a **directory** containing a `plugin.yaml` manifest, plus its templates, schemas, docs
and examples. That is the only definition of a plugin.

The registry finds such a directory two ways, both behind a single `PluginSource` Protocol in the
SDK:

- **Filesystem discovery.** Scan `./plugins/`, `~/.dps/plugins/`, and `$DPS_PLUGIN_PATH`, in that
  order.
- **Entry-point discovery.** An installed distribution declares
  `[project.entry-points."dps.plugins"]` resolving to a directory containing the same
  `plugin.yaml`. `pip install dps-plugin-postgres` installs a wheel whose payload is that directory.

The entry point is a **distribution mechanism**, not a second plugin type. An author writes one
thing; if they want PyPI distribution they wrap the directory in a six-line `pyproject.toml`.
There is one mental model and two locations.

`PluginSource.discover()` returns SDK `Plugin` objects. The core never sees them (see below).

### Conflict resolution: filesystem wins, and loudly

When two sources supply a plugin with the same `name`, the **filesystem entry wins**, and the
shadowing is **never silent**:

- a warning at load time, naming both sources;
- a `shadowed_by` field on the resolved plugin;
- a column in `dps plugins list`;
- the resolved source recorded in generated-project provenance.

Rationale: silent shadowing is the disease; precedence is not the cure. Tools that solved this -
`pip` reporting origin, `terraform providers`, `npm ls` - all made resolution **inspectable**
rather than refusing to run. A third party can create a conflict without the user touching the
conflicting plugin (by vendoring an overlapping plugin), and a global failure for a local problem
is hostile out of proportion to the risk.

Two escape hatches absorb the cases where determinism actually matters:

- `--strict-plugins` on the CLI turns shadowing into a hard error. This is where CI lives.
- **Server mode** (M6) disables filesystem discovery entirely. The conflict is then structurally
  impossible where the code-execution surface actually matters.
- `--plugin-path` adds to the search path. It is an addition, not the answer to conflicts.

### The core knows a *projection*, not a plugin

The SDK owns the `Plugin` type (templates, `settings_schema` path, `python_module`, docs, examples).
**The core does not.** Putting a `Plugin` dataclass in core would drag template layout and Python
module loading into a layer that never reads them, couple core's release cycle to the manifest
format, and start core absorbing the union of everything downstream.

Core declares what it needs to *reason about a technology*, behind a port, in the pattern M1
already established with `SettingsSchemaResolver`:

```python
# dps.core.ports.technology_catalog
@dataclass(frozen=True, slots=True)
class TechnologyProfile:
    technology: str
    category: StackCategory
    profile: DeploymentProfile | None


@runtime_checkable
class TechnologyCatalog(Protocol):
    def profile_for(self, technology: str) -> TechnologyProfile | None: ...
```

Recommendation and validation depend on the **port**. The SDK's registry produces a
`TechnologyProfile` from each `Plugin`. Core never learns what a template is, and when the manifest
gains `health_checks` in M9 and `starter_code` later, core does not change - it changes only when
core needs to reason about something new. This is a projection, not duplication.

### Package topology

```
dps-core                 model + ports + serialization      depends on nothing inner
dps-plugin-sdk           manifest parsing, registry,        depends on dps-core
                         PluginSource, Plugin, get_rules
dps-cli                  the `dps` command                  depends on dps-core + dps-plugin-sdk
dps-validation  (M3)     the validation engine              depends on dps-core ONLY
dps-recommendation (M4)  the recommendation engine          depends on dps-core ONLY
```

`dps-validation` and `dps-recommendation` are **separate packages** that depend on `dps-core` and
**not** on the SDK. This is what makes the `TechnologyCatalog` port necessary rather than
ceremonial: if either engine lived inside core, the port would exist for nothing.

`dps-cli` ships as the **first commit of M2**, even as a stub (`dps` prints "no plugins loaded").
Without it, M2 has nothing a user can run, and "demoable to a stranger in 60 seconds" - part of the
Definition of Done - is not achievable.

### Manifest v1 (`plugin.yaml`)

YAML, to match the project-file format. The version-1 fields:

| Field | Shape | Rule |
|---|---|---|
| `name` | slug | required, unique across the registry |
| `version` | string | the plugin's own version |
| `manifest_version` | int | required, `1`. See versioning below |
| `category` | `StackCategory` value | **strict**: unknown value rejected at load |
| `profile` | `DeploymentProfile` value or slug | **open enum**: known members consumed; unknown slug warns and is treated as no-hint |
| `requires_dps` | version spec | forward-compatibility floor; see below |
| `settings_schema` | inline mapping **or** path string | path-referenced is the documented default |
| `python_module` | dotted path | **reserved in M2, loaded in M3** |
| `templates` | mapping of target -> path | path-referenced; consumed by M5 |

**Why strict `category`, open `profile`.** The two fields differ in kind. `category` is structural:
every component has one, the model requires it, consumers must handle it exhaustively, and there is
no safe fallback for an unknown value - dropping it corrupts the model and coercing it lies. Lenient
defers the failure somewhere worse. `profile` is advisory, optional, and consumed heuristically by
one engine; an unknown profile is *no hint*, which is exactly what an absent profile already means.

**Forward compatibility via `requires_dps`.** A plugin declares `requires_dps: ">=0.4"`. DPS
refuses it with an actionable "upgrade DPS" instead of loading it half-broken. This is the same
shape as the existing `UnsupportedSchemaVersionError`, so it is one pattern rather than two. The
right answer to "plugins targeting newer DPS" is a declared floor, not leniency in the loader.

**`settings_schema` accepts inline or path, path is the default.** A separate `.json` file gets
JSON Schema tooling for free - editor validation via `$schema`, `check-jsonschema` in the plugin's
own CI, `$ref` to shared definitions. JSON Schema embedded in YAML is a schema-in-a-schema that no
tool understands. But a five-line schema in its own file is silly, so the inline mapping form is
also accepted. The plugin guide documents the path form so the ecosystem converges.

**Versioning.** `manifest_version: 1` is required from the first plugin. The manifest *will* evolve
- M4 formalises `profile` semantics, M5 introduces template variables, M9 adds Helm variants - and
without a version field the registry cannot distinguish "this plugin omits `helm_template` because
it predates M9" from "this plugin is broken". The precedent is the project-file `schema_version`.
No semver ranges or compatibility matrices until a second format version actually exists; YAGNI
applies to the complexity, not to the version field itself.

### Path confinement (security)

Every path-referenced manifest field (`settings_schema`, `templates.*`, and anything added later)
resolves **relative to the plugin directory** and is rejected if it escapes:

- no `..` components;
- no absolute paths;
- symlinks that resolve outside the plugin directory are rejected.

This is stated once, field-agnostic, because it is one class of vulnerability. `settings_schema:
../../../etc/passwd` is a read primitive today; once M5 loads templates by path, a traversal in a
template field is worse - arbitrary file *contents* flow into generated output. Stating the rule
generally means M5 and M9 do not each rediscover it.

### Capability module (`python_module`)

> **Superseded by [ADR-0009](ADR-0009-capability-module-contract.md) (M3).** The contract
> below reserved the slot; implementing it in M3 widened `validate` to take a `RuleContext`
> and defined how the module is located. The section is left as written, because the record
> of what was believed is the point.

A plugin may declare `python_module: dps_plugin_postgres.rules`, loaded only when present. The
escape hatch is genuinely rare: JSON Schema's `if/then` handles more than people expect
(`wal_level: logical` requiring `max_replication_slots >= 1` is declarative).

The module contract is a **Protocol**, not attribute lookup - the same pattern as
`SettingsSchemaResolver`, `runtime_checkable` so load-time conformance is checkable, and authors
get type checking in their own repo. The manifest does **not** mandate a class name; it mandates one
module-level factory:

```python
def get_rules() -> PluginRules: ...
```

A factory rather than a module-level instance, because it allows lazy construction and lets the SDK
pass context later without breaking every plugin.

**Validation-only for M2/M3.** No lifecycle hooks (`on_load`, `before_generate`,
`after_generate`). Designing them now means designing against an imagined generator; M5 would then
inherit a wrong abstraction or break plugin authors in its first release. This is YAGNI, sharpened.

**Reserve the field in M2, implement loading in M3.** `python_module` is a validation feature and
M3 is the validation milestone - but the manifest is the expensive thing to change, so the slot
exists in `manifest_version: 1` rather than forcing a bump. An M2 exit question is set: if the three
reference plugins (Postgres, Airflow, Kafka, dbt) need no Python at all, that is evidence about how
big the escape hatch should be. It might be smaller than either of us thinks.

### Dependency placement

The `jsonschema` dependency lands in the **plugin SDK distribution**, not in `dps-core`. Core stays
at `pydantic` + `pyyaml`, per ADR-0002 and ADR-0003. Settings validation is a plugin responsibility
and its tooling lives with it.

### Security posture

- **`python_module` is arbitrary code execution.** Its trust boundary is identical to
  `pip install`: the user trusts what they install. A user who runs
  `pip install dps-plugin-sketchy` is in the same position as one who runs `pip install sketchy`.
  DPS adds no new risk here that pip does not already accept.
- **Filesystem plugins.** Anyone who can write to `~/.dps/plugins/` or `$DPS_PLUGIN_PATH` already
  owns the user's shell. The residual risk is an untrusted file landing in a scanned directory in a
  shared or CI environment; that is mitigated environmentally (path hygiene, `--strict-plugins`, not
  loading root-owned paths in containers), not architecturally.
- **The genuinely novel DPS risk** is one pip does not have: DPS *generates and runs infrastructure*
  (Docker Compose with ports, volumes, bind mounts), so a malicious plugin could ship a template
  that binds Postgres to `0.0.0.0:5432` with no password. Two properties contain it: secrets are
  `SecretRef` with no value field (ADR-0004), and `Component.settings` is opaque to core. The real
  safety net is operational: **DPS never auto-executes generated artifacts.** Generation and
  execution are separate commands, and the user reviews the generated artifact before
  `docker compose up`. Reviewed config is the safety net.

Signing or verification of plugin provenance is deferred; it is a Phase E concern, not a v1.0 one.

## Alternatives considered

**Entry points only (per the literal reading of ADR-0002).** Idiomatic and minimal. Rejected: a
plugin that is "a folder of YAML + Jinja2" - the majority case - should not have to be a Python
package with a `pyproject.toml` and an entry point to be loadable. Filesystem discovery is what
serves the local-author and quick-experiment case; entry points serve distribution. Removing either
narrows the audience.

**Filesystem only.** Simplest authoring. Rejected: there is no path from "a folder on my machine"
to "installable from PyPI" without a second discovery mechanism, and the ecosystem will want PyPI
distribution.

**Two plugin types** (declarative plugins vs Python plugins), each with their own loader.
Rejected: it creates two mental models for authors and two maintenance surfaces. The chosen model is
one definition and two locations, with Python as an orthogonal opt-in inside the single definition.

**Hard error on name conflict.** Maximally safe. Rejected: a conflict can be created by a third
party without the user touching the conflicting plugin, and refusing to start is a global failure
for a local problem. The disease is invisibility, not precedence; every comparable tool chose
inspectable resolution over refusal. `--strict-plugins` gives CI the determinism it needs without
imposing it on interactive users.

**Core owns a `Plugin` dataclass.** Maximally convenient for engines. Rejected: it drags template
layout and module loading into core, couples core's release cycle to the manifest, and begins core
absorbing downstream's union. The `TechnologyCatalog` projection gets recommendation and validation
what they actually need - `technology`, `category`, `profile` - without the cost.

**Lenient `category` (warn and load).** Friendlier to plugins targeting newer DPS. Rejected: there
is no safe fallback for an unknown category (dropping corrupts the model, coercing lies), and
`requires_dps` is the correct forward-compat mechanism - declared, diagnosable, one pattern.

**Freeform `profile` string.** Maximally flexible. Rejected for governance: `profile` is advisory
and consumed heuristically, so unknown values *do* have a safe fallback (no hint), but an entirely
freeform field invites fragmentation the recommendation engine cannot see. An open enum with known
members, unknown tolerated, and `dps plugins lint` reporting the unknowns gets both safety and
flexibility.

**Mandated class name for the capability module.** Familiar from other plugin systems. Rejected: a
module-level `get_rules()` factory allows lazy construction and lets the SDK evolve the context it
passes without breaking every plugin at once.

**Lifecycle hooks in M2 (`on_load`, `before_generate`, `after_generate`).** Rejected: `before_generate`
needs a generation context type that does not exist until M5. Designing the hook now means designing
against an imagined generator; M5 would inherit a wrong abstraction. Validation-only keeps the
surface honest about what M2 and M3 actually need.

## Consequences

- Adding a technology touches no core code. The property ADR-0003 depends on holds, and the seam
  M1 left (`SettingsSchemaResolver`) is now supplied for real.
- The plugin contract is documented, versioned, and confined; a plugin author can write a
  declarative plugin without reading DPS source, and distribute it via PyPI when ready.
- Core gains one new port (`TechnologyCatalog`) and one new enum (`DeploymentProfile`, open). Both
  are additive and require no change to existing project files.
- `dps-core` and `dps-plugin-sdk` have separate release cycles, decoupled by the
  `TechnologyCatalog` projection. Core changes when core needs to reason about something new, not
  when the manifest gains a field downstream reads.
- The CLI exists from the first M2 commit. M2 has something runnable on day one.
- Shadowing is resolvable but not silent; users in CI or server mode can make it impossible.
- The cost of a second manifest format version is real but bounded: a migration on
  `manifest_version`, the same pattern as project-file migrations. The version field makes that
  migration possible; without it, it would not be.
- Two discovery paths exist. That is a maintenance surface, paid for a single author model and
  distribution reach. The alternative - one path - narrows the audience more than the extra path
  costs.

## Implementation notes (M2)

Recorded here rather than in a superseding ADR, because none of it reverses a decision above - it
is what building the thing revealed about how the decisions cash out. Anything that *changes* a
decision still needs a new ADR.

**`--strict-plugins` covers load failures as well as name conflicts.** The Decision above scopes it
to shadowing. Implementation showed the two belong together: a broken plugin and an ambiguous
plugin set are the same problem for CI, which wants the build to fail rather than to proceed with
a plugin set that is not what the author intended. The interactive default is unchanged - both are
reported, neither is fatal.

**Confinement is checked twice, not once.** Checking only when the manifest is parsed leaves a
window in which a symlink swapped afterwards escapes the plugin directory. `Manifest.resolve_path`
re-checks at every read, and callers are forbidden from joining paths themselves.

**A declared-but-unreadable settings schema is an error.** The Decision says settings are validated
against the plugin's schema; it did not say what happens when the schema cannot be read. Treating
it as "no schema" makes it indistinguishable from a plugin that declares none, which would let a
typo in a filename silently restore permissive behaviour for one technology. It is a reported load
failure instead.

**Unknown `profile` slugs are retained, not discarded.** The open enum is justified above by
`dps plugins lint` reporting the fragmentation it permits. That reporting is only possible if the
raw slug survives parsing, so `Manifest.profile_raw` keeps it alongside the resolved member.

## Future considerations

- **`manifest_version: 2`.** Arrives when a field has to change shape rather than be added. Until
  then, additions are backward-compatible. The migration machinery should be written when a second
  format version is concrete, not speculatively.
- **Lifecycle hooks.** Reopened when M5 (Artifact Generator) exists and there is a real generation
  context to design them against. Until then `python_module` is validation-only.
- **Server mode and trust.** When M6 lands, filesystem discovery is disabled in server mode and the
  threat model for `python_module` narrows to "installed packages only". That is the right time to
  revisit whether signing or provenance verification is worth building.
- **Catalog/lineage/governance categories.** [ADR-0007](ADR-0007-data-quality-category.md) adds
  `DATA_QUALITY` alone and explicitly does not cover catalog, lineage, or governance. OpenMetadata
  and DataHub are catalog/lineage, not quality; filing them here is a category error. Each of those
  is its own future decision.
- **Multi-target template variants.** M5 adds Docker Compose templates; M9 adds Helm. The manifest
  gains `templates.helm` alongside `templates.docker-compose`. `requires_dps` and
  `manifest_version` make that addition clean.
