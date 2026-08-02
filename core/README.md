# dps-core

The core of [Data Platform Studio](../README.md): the **Canonical Project Model** and the
abstractions every other package depends on.

`dps-core` is the innermost layer of the architecture (see
[ADR-0001](../docs/architecture/ADR/ADR-0001-clean-architecture.md)). It depends on nothing inside
DPS, and it never imports from `backend/`, `frontend/`, or `plugins/`. Dependencies point inward,
toward this package.

Runtime dependencies are deliberately limited to `pydantic` and `pyyaml`.

```python
from dps.core.model import Component, Connection, Project, StackCategory, ConnectionRole
from dps.core.serialization import dump_project, load_project_text

project = Project(name="analytics-platform").with_component(
    Component(id="warehouse", technology="clickhouse", category=StackCategory.WAREHOUSE)
)
print(dump_project(project))
```

See [docs/project-model/](../docs/project-model/) for the full module documentation.
