# ADR-0009: The capability module contract

## Status

Accepted (2026-08-06, M3).

Supersedes the **Capability module (`python_module`)** section of
[ADR-0006](ADR-0006-plugin-model.md). Everything else in ADR-0006 stands.

## Context

ADR-0006 reserved a slot in manifest v1 for a plugin to contribute its own validation rules:

```python
class PluginRules(Protocol):
    def validate(self, component: Component) -> tuple[SettingsIssue, ...]: ...


RULES_FACTORY = "get_rules"
```

The slot was reserved and nothing implemented it, which was the point - the manifest format is
expensive to change, so the field existed before the machinery. M3 is the milestone that loads it,
and building it surfaced two problems with the reserved shape.

**The signature is too narrow.** `validate(component)` lets a plugin inspect only its own
component. But the rules a plugin most wants to write are about its *neighbours*: dbt writing into
two warehouses is ambiguous, and Spark Streaming without checkpoint storage is a defect. A
component-only signature makes plugins permanently second-class - able to re-check what the JSON
Schema already checked, and nothing more.

**The field's meaning does not work for filesystem plugins.** `python_module: dps_plugin_pg.rules`
reads as an importable dotted path. That works for a pip-installed plugin and fails for a directory
dropped into `~/.dps/plugins/`, which is not on `sys.path`. Code would have become a privilege of
installed plugins, quietly breaking ADR-0006's central claim that a plugin is a directory.

Both are cheap to fix now, while no plugin implements the contract, and expensive later.

## Decision

### `validate` takes a `RuleContext`

```python
def validate(self, component: Component, context: RuleContext) -> tuple[Issue, ...]: ...
```

`RuleContext` is a frozen dataclass in `dps.core.ports.component_rules` carrying `project`,
`catalog`, and a derived `graph` property.

A context rather than a second positional argument, so the *next* thing a rule needs can be added
without breaking every plugin that implements the signature. Same reasoning that made
`get_rules()` a factory rather than a module-level instance.

### `python_module` resolves inside the plugin directory first

1. `<plugin_dir>/<python_module>.py`, or `<plugin_dir>/<python_module>/__init__.py`, loaded by path
   through the manifest's existing confinement.
2. Otherwise `importlib.import_module`, for a plugin keeping its rules inside an installed package.

An installed plugin's payload directory *is* its plugin directory, so `rules.py` next to
`plugin.yaml` behaves identically either way. The value stays a **module name**, not a filename:
`rules`, not `rules.py`. Names are validated as dotted identifiers at manifest-parse time, so a
path-shaped value is refused as the nonsense it is rather than mangled into a path.

Loaded modules are namespaced in `sys.modules` as
`dps_plugin_capability.<plugin>.<module>`, so two plugins may each ship a module called `rules`
without colliding, and neither can shadow a real installed package.

### Failure is reported, specific, and never fatal

There are six distinct ways this goes wrong: the module is missing, it raises on import, it defines
no factory, the factory is not callable, the factory raises, or what it returns does not implement
the Protocol. Each produces its own message naming the plugin and the module.

At the registry boundary these become issues attributed to the component -
`plugin.rules-unavailable` - and an exception escaping `validate` becomes `plugin.rule-raised`. A
misbehaving plugin is a defect in that plugin, not a reason to stop validating the rest of the
project.

**A rule reports a problem by returning an issue, never by raising.** The contract says so, and the
registry enforces it by converting a raise into a reported defect.

### Still validation only

No lifecycle hooks. `before_generate` needs a generation-context type that does not exist, so
designing it now means M5 inheriting a wrong abstraction or breaking every plugin in its first
release. Unchanged from ADR-0006.

## Alternatives considered

**Keep `validate(component)`.** Honours the reserved contract exactly, and is simpler. Rejected:
it permanently prevents the rules plugins most want to write, and the reference plugin could not
have been written at all - `dbt.ambiguous-target` is the whole reason the seam exists.

**`validate(component, project)`.** Widens just enough for the known cases. Rejected: the next
addition breaks the signature again. A context costs nothing extra and is the difference between
one breaking change and a series of them.

**Interpret `python_module` only as an installed dotted path**, requiring code-bearing plugins to
be pip-installed. Defensible on security grounds - it is roughly the line ADR-0006 draws for
server mode. Rejected as the *general* rule because it breaks local plugin development: an author
iterating on rules would have to reinstall on every edit. Server mode disabling filesystem
discovery entirely, as ADR-0006 already specifies, is the better-placed control.

**Load the module with `exec()` into a namespace** rather than through `importlib`. Fewer moving
parts. Rejected: no `sys.modules` entry means no relative imports, no `__name__`, and tracebacks
that name `<string>`. A plugin author debugging their own rule deserves a real module.

**Let the plugin return a list of `Rule` objects** rather than one `PluginRules`, mirroring the
engine's own rule shape. Attractive for symmetry. Deferred: it doubles the contract surface, and
nothing yet needs a plugin to expose its rules individually. `PluginRules.validate` can dispatch
internally, which is what `plugins/dbt` does.

## Consequences

- A plugin can express a rule about its neighbours, which is what makes the seam worth having.
- Filesystem and entry-point plugins are equally capable. "A plugin is a directory" survives
  contact with code.
- Rule loading is lazy and cached per plugin, so a project that never validates never imports a
  plugin's Python.
- Loading plugin code executes third-party Python in the DPS process. On a laptop that is the same
  trust level as anything else installed; server mode disables filesystem discovery for exactly
  this reason (ADR-0006). Nothing here changes that posture, and there is still no sandbox.
- The reserved manifest field did not need a version bump, which is the payoff for reserving it in
  v1.

## Future considerations

- **Passing more through `RuleContext`** - the settings resolver, a logger, the environment being
  validated. Each addition is now non-breaking, which was the point.
- **Rule ids from plugins are unnamespaced.** `plugins/dbt` uses `dbt.*` by convention, and nothing
  enforces it. If two plugins ever collide, the registry should prefix them with the technology.
- **Sandboxing or signing** plugin code. Worth revisiting when M6 lands and DPS runs somewhere
  other than a developer's laptop.
- **Project-level plugin rules**, if a plugin ever needs to say something about the architecture
  rather than about one of its components. See ADR-0008's alternatives.
