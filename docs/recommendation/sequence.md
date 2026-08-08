# Recommendation Engine - Sequences

## `dps recommend`

```mermaid
sequenceDiagram
    participant User
    participant CLI
    participant Codec as serialization
    participant Reg as Registry
    participant V as Validator
    participant R as Recommender

    User->>CLI: dps recommend dps.project.yaml
    CLI->>Codec: load_project(path)
    alt file missing, malformed, or not a valid project
        CLI-->>User: "dps: could not read ..." on stderr, exit 1
    end
    Codec-->>CLI: Project

    CLI->>Reg: Registry(sources, strict)
    CLI->>V: Validator(catalog=reg, settings=reg, component_rules=reg)
    CLI->>V: validate(project)
    V-->>CLI: ValidationReport

    CLI->>R: Recommender(catalog=reg, validator=v)
    CLI->>R: recommend(project, report.issues)
    R-->>CLI: RecommendationReport

    alt --accept ID given
        CLI->>R: report.by_id(ID)
        alt no match
            CLI-->>User: "dps: no suggestion ..." on stderr, exit 1
        end
        CLI->>CLI: suggestion.apply(project)
        CLI->>Codec: save_project(updated, output)
        CLI-->>User: "dps: applied ..., wrote ..."
    else no --accept
        CLI-->>User: suggestions, rejections (with reason), failures
        CLI-->>User: "accept one with: dps recommend --accept ID"
    end
```

## Inside `recommend`

```mermaid
sequenceDiagram
    participant R as Recommender
    participant Rule as each RecommendationRule
    participant S as a proposed Suggestion
    participant V as Validator
    participant Report as RecommendationReport

    R->>R: RecommendationContext(project, catalog, issues)
    R->>R: original_errors = frozenset(errors in issues)

    loop every rule, in registration order
        R->>Rule: propose(context)
        alt the rule raises
            R->>R: Issue(recommendation.rule-failed)
            Note over R: the other rules still run
        end
        Rule-->>R: suggestions
    end

    loop every proposed suggestion
        R->>S: apply(project)
        alt apply() raises
            R->>R: Issue(recommendation.suggestion-failed)
        else apply() succeeds
            S-->>R: candidate project
            R->>V: validate(candidate)
            V-->>R: candidate errors
            alt candidate has a new error not in original_errors
                R->>R: RejectedSuggestion(suggestion, reason)
            else no new error
                R->>R: accepted
            end
        end
    end

    R->>Report: of(accepted, rejected, failures)
    Report->>Report: sort each bucket
    Report-->>R: deterministic report
```

The materialising `try` around `apply()` and the re-validation both happen per suggestion, not
once for the batch — one suggestion introducing an error says nothing about whether another,
unrelated suggestion is also unsafe.

## Where a suggestion's safety is actually decided

```mermaid
flowchart TD
    A[Suggestion proposed by a rule] --> B[apply to a candidate project]
    B -->|raises| F[recommendation.suggestion-failed]
    B -->|succeeds| C[Validator.validate the candidate]
    C --> D{new errors vs. the original project?}
    D -->|yes| E[RejectedSuggestion, reason = the new errors]
    D -->|no| G[accepted, appears in report.suggestions]

    style F fill:#7f1d1d,color:#fff
    style E fill:#7f1d1d,color:#fff
    style G fill:#2d6a4f,color:#fff
```

Nothing here is a lighter-weight approximation of validation — `C` is the same `Validator` the CLI
uses for `dps validate`, run against the exact candidate `apply()` produced.

## What M10 will add

```mermaid
flowchart LR
    Ctx[RecommendationContext] --> Rules[RecommendationRule.propose]
    Ctx --> Advisor[Advisor.advise - M10]
    Rules --> Gate[apply + re-validate]
    Advisor --> Gate
    Gate --> Report[RecommendationReport]

    style Advisor fill:#1e3a5f,color:#fff
```

An AI advisor is, from the engine's point of view, just another proposer feeding the same gate —
not a second pipeline with looser scrutiny. `Advisor` is declared in `advisor.py` now so the
dependency direction is settled; `Recommender` does not call one yet.
