# dps-recommendation

The deterministic recommendation engine: proposes changes to a project, and verifies every one of
them by actually validating the candidate it would produce before offering it.

Depends on `dps-core` and `dps-validation`. Not `dps-plugin-sdk` - it receives a `Validator` and a
`TechnologyCatalog` already wired to the plugin registry, the same way `dps-validation` receives its
ports.

```python
from dps.core.serialization import load_project
from dps.recommendation import Recommender
from dps.validation import Validator

project = load_project("dps.project.yaml")
validator = Validator()
report = Recommender(validator=validator).recommend(project, validator.validate(project).issues)

for suggestion in report.suggestions:
    print(suggestion.summary)
    project = suggestion.apply(project)  # accept it
```

See [docs/recommendation/](../docs/recommendation/overview.md) and
[ADR-0010](../docs/architecture/ADR/ADR-0010-recommendation-representation.md).
