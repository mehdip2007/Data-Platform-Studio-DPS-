"""Data Platform Studio validation engine.

Rules that explain **why** an architecture is wrong, not merely that it is.

The Canonical Project Model guarantees a project is *structurally* valid: no duplicate ids, no
dangling connections, no self-edges. This package answers the question the model cannot - whether
the architecture makes sense.

```python
from dps.core.serialization import load_project
from dps.validation import Validator

report = Validator().validate(load_project("dps.project.yaml"))
```

Depends on ``dps-core`` and nothing else inside DPS (ADR-0006). Plugin-contributed rules and
settings schemas arrive through ports the core declares and the plugin registry implements, so the
engine never imports the SDK.
"""

from dps.core.issues import Issue, Severity
from dps.core.ports.component_rules import RuleContext
from dps.validation.engine import Validator
from dps.validation.report import ValidationReport
from dps.validation.rule import Rule
from dps.validation.rules import default_rules

__version__ = "0.2.0"

__all__ = [
    "Issue",
    "Rule",
    "RuleContext",
    "Severity",
    "ValidationReport",
    "Validator",
    "__version__",
    "default_rules",
]
