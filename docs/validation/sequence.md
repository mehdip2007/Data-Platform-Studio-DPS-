# Validation Engine - Sequences

## `dps validate`

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant Codec as serialization
    participant Reg as Registry
    participant V as Validator

    User->>CLI: dps validate dps.project.yaml
    CLI->>Codec: load_project(path)
    alt file missing, malformed, or not a valid project
        CLI-->>User: "dps: could not read ..." on stderr, exit 1
        Note over CLI: a user error, never a traceback
    end
    Codec-->>CLI: Project

    CLI->>Reg: Registry(sources, strict)
    Note over Reg: one object satisfying all three ports
    CLI->>V: Validator(catalog=reg, settings=reg, component_rules=reg)
    CLI->>V: validate(project)
    V-->>CLI: ValidationReport

    CLI-->>User: issues grouped by component, remedy on its own line
    CLI-->>User: plugin load failures on stderr
    Note over CLI: exit 1 on errors;<br/>on warnings only with --warnings-as-errors
```

## Inside `validate`

```mermaid
sequenceDiagram
    participant V as Validator
    participant R as each Rule
    participant Report as ValidationReport

    V->>V: RuleContext(project, catalog)
    loop every rule, in registration order
        V->>R: check(context)
        alt the rule raises
            Note over V: materialised inside the try -<br/>a generator that raises lazily<br/>would otherwise escape
            V->>V: Issue(engine.rule-failed)
            Note over V: the other rules still run
        end
        R-->>V: issues
    end
    V->>Report: of(all issues)
    Report->>Report: sort by severity, rule, components, path
    Report-->>V: deterministic report
```

## How a plugin's own rule reaches the engine

The seam that lets `dps-validation` use plugin code without importing the plugin SDK.

```mermaid
sequenceDiagram
    participant Rule as PluginContributedRules
    participant Port as ComponentRuleProvider
    participant Reg as Registry (SDK)
    participant Cap as capability loader
    participant Mod as plugins/dbt/rules.py

    Note over Rule,Port: engine side - knows only the port
    Rule->>Port: issues_for(component, context)
    Note over Port,Reg: the CLI wired the registry in as the port
    Reg->>Reg: which plugin owns component.technology?
    Reg->>Cap: load_plugin_rules(manifest)
    Cap->>Cap: plugins/dbt/rules.py? yes - load by path
    Cap->>Mod: get_rules()
    Mod-->>Cap: DbtRules
    Cap->>Cap: implements PluginRules? validate callable?
    Cap-->>Reg: rules (cached per plugin)
    Reg->>Mod: rules.validate(component, context)
    alt the plugin raises
        Reg-->>Rule: Issue(plugin.rule-raised)
        Note over Reg: a defect in the plugin,<br/>not a reason to stop
    end
    Mod-->>Reg: issues
    Reg->>Reg: attribute each to the component
    Reg-->>Rule: issues
```

The engine never learns what a manifest, a plugin directory or a capability module is. It asks the
port a question and gets issues back.

## Where the two settings paths diverge

```mermaid
flowchart TD
    A[Component] --> B{Does any plugin<br/>provide this technology?}
    B -->|no| C[technology.unknown - error]
    C --> D[settings rule skips it]
    B -->|yes| E[settings.schema<br/>against the plugin's JSON Schema]
    B -->|yes| F[plugin's own rules<br/>via the capability module]

    style C fill:#7f1d1d,color:#fff
```

The skip on the left is deliberate. Both `technology.unknown` and the resolver would otherwise
report the same fact under different ids, which doubled the report on a project with no plugins
installed.

## What M4 will add

```mermaid
flowchart LR
    P[Project] --> V[Validation M3]
    V --> Report[issues, each with a remedy]
    Report --> R[Recommendation M4]
    R --> Patch[a proposed change<br/>to the model]
    Patch --> P

    style V fill:#2d6a4f,color:#fff
```

Several rules already know exactly what the fix is — that is what `remedy` holds. Turning a remedy
into a *proposed model change* is the recommendation engine's job, not the validator's, which is
why `dps validate --fix` does not exist yet.
