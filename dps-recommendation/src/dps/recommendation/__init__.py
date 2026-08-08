"""Data Platform Studio recommendation engine.

Proposes changes to a project, and verifies every one of them by actually validating the candidate
it would produce before offering it.

```python
from dps.core.serialization import load_project
from dps.recommendation import Recommender
from dps.validation import Validator

project = load_project("dps.project.yaml")
validator = Validator()
report = Recommender(validator=validator).recommend(project, validator.validate(project).issues)
```

Depends on ``dps-core`` and ``dps-validation``, not ``dps-plugin-sdk`` (ADR-0010). The technology
catalog and the ``Validator`` used to verify suggestions both arrive already wired to the plugin
registry, the same way ``dps-validation`` receives its ports.
"""

from dps.core.issues import Issue, Severity
from dps.recommendation.advisor import Advisor
from dps.recommendation.context import RecommendationContext
from dps.recommendation.engine import Recommender
from dps.recommendation.report import RecommendationReport, RejectedSuggestion
from dps.recommendation.rule import RecommendationRule
from dps.recommendation.rules import default_rules
from dps.recommendation.suggestion import AddConnection, Suggestion, UpdateComponentTechnology

__version__ = "0.2.0"

__all__ = [
    "AddConnection",
    "Advisor",
    "Issue",
    "RecommendationContext",
    "RecommendationReport",
    "RecommendationRule",
    "Recommender",
    "RejectedSuggestion",
    "Severity",
    "Suggestion",
    "UpdateComponentTechnology",
    "__version__",
    "default_rules",
]
