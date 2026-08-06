# dps-validation

The validation engine: rules that explain **why** an architecture is wrong, not merely that it is.

Depends on `dps-core` and nothing else inside DPS. Plugin-contributed rules and settings schemas
reach it through ports the core declares and the plugin registry implements, so the engine never
imports the plugin SDK.

```python
from dps.core.serialization import load_project
from dps.validation import Validator

report = Validator().validate(load_project("dps.project.yaml"))
for issue in report.issues:
    print(issue)
print("valid" if report.is_valid else f"{len(report.errors)} error(s)")
```

See [docs/validation/](../docs/validation/overview.md).
