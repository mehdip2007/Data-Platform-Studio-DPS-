"""Data Platform Studio artifact generator.

Renders a validated project into deployment artifacts. M5 renders exactly one target, Docker
Compose; adding another (M9's Helm) is a new manifest key and a new plugin template, not a
redesign (ADR-0011).

Depends on ``dps-core`` ONLY, mirroring ``dps-validation`` (ADR-0006, ADR-0011). The
``TemplateProvider`` used to resolve a technology's template arrives already wired to the plugin
registry, the same way ``dps-validation`` receives its ports.
"""

from dps.generation.engine import Generator
from dps.generation.report import GenerationProblem, GenerationReport

__version__ = "0.2.0"

__all__ = [
    "GenerationProblem",
    "GenerationReport",
    "Generator",
    "__version__",
]
