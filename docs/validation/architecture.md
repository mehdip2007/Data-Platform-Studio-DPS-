# Validation Engine - Architecture

## Position in the system

```
                    dps-cli
                   /       \
                  v         v
        dps-validation   dps-plugin-sdk
                  \         /
                   v       v
                    dps-core
```

`dps-validation` depends on `dps-core` and **not** on the plugin SDK ([ADR-0006]). Everything it
needs from the plugin world arrives through three ports the core declares and the registry
implements:

| Port | Question it answers |
|---|---|
| `TechnologyCatalog` | What layer does this technology sit in? |
| `SettingsSchemaResolver` | Are these settings acceptable? |
| `ComponentRuleProvider` | What does the owning plugin itself want to say? |

That constraint is the reason those ports are load-bearing rather than ceremonial. Had the engine
lived in core, or been allowed to import the SDK, they would exist for nothing.

`dps-cli` passes the plugin `Registry` for all three — it satisfies each one structurally.

## Module layout

```
dps-validation/src/dps/validation/
├── rule.py       the Rule Protocol
├── report.py     ValidationReport
├── engine.py     Validator
└── rules/
    ├── graph.py         cycles, isolated components
    ├── dependencies.py  the category-level "X without Y" rules
    ├── ports.py         host port conflicts
    ├── technology.py    unknown technology, category mismatch
    └── settings.py      the two rules that delegate to a plugin
```

## What a rule is

```python
@runtime_checkable
class Rule(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def description(self) -> str: ...
    def check(self, context: RuleContext) -> Iterable[Issue]: ...
```

Small enough that each is testable on its own — which is why the test suite has per-rule tests
rather than one integration assertion over the whole set.

`id` and `description` are **read-only properties** rather than plain attributes. A mutable
protocol attribute would exclude frozen dataclasses, and `MissingCounterpart` is one.

## The parameterised rule

Seven of the eleven rules are the same shape: *a component in this layer, with no connection of
these roles, in this direction*. `MissingCounterpart` is one frozen dataclass instantiated seven
times rather than seven near-identical classes — six copies of that logic would be six places to
fix a bug in. Each instance still carries its own stable `id`, so a user filters them individually
and cannot tell they share an implementation.

## Where a rule's dependencies come from

Two rules need a port. They take it in the **constructor**:

```python
SettingsMatchSchema(resolver)
PluginContributedRules(provider)
```

The context carries what *every* rule may look at — the project, its graph, the catalog. A
dependency that two rules have belongs in those two rules, where it is visible in the signature and
can be faked with a stub.

An earlier draft subclassed `RuleContext` to smuggle the extra ports through it. That worked, and
it was fragile: a frozen slotted dataclass with a hand-written `__init__` calling
`object.__setattr__`, whose equality and repr silently ignored the added fields. Constructor
injection is duller and correct.

## Failure isolation

```python
try:
    return tuple(rule.check(context))
except Exception as exc:
    return (Issue(rule="engine.rule-failed", ...),)
```

Two details carry weight.

**`tuple(...)` inside the `try`.** Most rules are generators, and a generator does not run until
consumed. Returning `rule.check(context)` unmaterialised would let a lazily-raising rule escape the
handler and take down the run. There is a test for exactly that.

**Report, do not re-raise.** An engine that dies on the first buggy rule tells the user nothing
about the other twenty — the same reasoning behind the plugin registry converting a misbehaving
plugin into an issue rather than an exception.

## Determinism

`ValidationReport.of()` sorts by `(severity, rule, components, path)`. Reports are rendered,
diffed and asserted on; an order that depends on which rule happened to run first makes every
downstream comparison unstable for no reason. Rule registration order therefore affects nothing
except readability of `default_rules()`.

## Why the settings rule skips unknown technologies

`UnknownTechnology` already reports a technology no plugin provides, and a resolver asked about one
will say so too. Reporting one fact under two rule ids doubled the length of the report on a
project with no plugins installed — which was the first thing running the engine against the
committed example revealed. `SettingsMatchSchema` consults the catalog and skips.

[ADR-0006]: ../architecture/ADR/ADR-0006-plugin-model.md
