# dps-generation

Renders a validated project into deployment artifacts. M5 renders one target: Docker Compose.

Depends on `dps-core` only. The `TemplateProvider` used to resolve a technology's template for a
target arrives already wired to the plugin registry, the same way `dps-validation` receives its
ports.

```python
from dps.core.serialization import load_project
from dps.generation import Generator
from dps.plugin_sdk.registry import Registry

project = load_project("dps.project.yaml")
report = Generator(templates=Registry()).generate(project)
for path, content in report.artifacts.items():
    print(path)
```

See [docs/generation/](../docs/generation/overview.md) and
[ADR-0011](../docs/architecture/ADR/ADR-0011-artifact-generation.md).
