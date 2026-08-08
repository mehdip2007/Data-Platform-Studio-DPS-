# Artifact Generator - API Reference

Importable from `dps.generation`.

## `Generator`

```python
from dps.generation import Generator

generator = Generator(templates=registry)
report = generator.generate(project)
```

| Member | Returns |
|---|---|
| `Generator(templates=None)` | A generator. `templates` defaults to `PermissiveTemplateProvider()` (knows no templates, so everything is skipped). |
| `.generate(project) -> GenerationReport` | Renders the project's components into artifacts, skipping any without a template. |

## `GenerationReport`

```python
@dataclass(frozen=True, slots=True)
class GenerationReport:
    artifacts: Mapping[str, str]  # relative path -> file content
    problems: tuple[GenerationProblem, ...]
```

| Member | Returns |
|---|---|
| `.artifacts` | A mapping of relative output path to rendered file content. Empty when nothing was generated. |
| `.problems` | Every problem encountered, in the order they were found. |
| `.ok` | `True` if at least one artifact was produced. |

## `GenerationProblem`

```python
@dataclass(frozen=True, slots=True)
class GenerationProblem:
    component_id: str | None  # the component, or None for a project-level problem
    message: str
```

## The plugin template contract

A plugin declares its Docker Compose template in `plugin.yaml`:

```yaml
templates:
  docker-compose: templates/docker-compose.yml.j2
```

The template receives one variable, `component`, with these fields:

| Field | Type | Description |
|---|---|---|
| `component.id` | `str` | The component's slug identifier. |
| `component.technology` | `str` | The plugin name (same as `Component.technology`). |
| `component.version` | `str \| None` | The version the component declares, or `None`. |
| `component.display_name` | `str` | The component's display name, or its id if unset. |
| `component.settings` | `dict[str, Any]` | The component's frozen settings, as plain builtins. |

A template MAY set these keys in its rendered YAML fragment:

| Key | Purpose |
|---|---|
| `image` | The Docker image to run. |
| `command` | The container's entrypoint command override. |
| `environment` | Technology-specific environment entries (a YAML sequence of `KEY=value` strings). |

A template MUST NOT set these keys - the engine owns them and silently overwrites them:

| Key | Owned by the engine because |
|---|---|
| `ports` | The model declares port bindings. |
| `volumes` | The model declares volume mounts. |
| `deploy` | The model declares resource requests. |
| `depends_on` | The project graph declares startup ordering. |
| `environment` (secret entries) | `SecretRef` entries become `KEY=${KEY}` placeholders. |

The reference template (`plugins/postgres/templates/docker-compose.yml.j2`):

```jinja
image: postgres:{{ component.version or "16" }}
{% if component.settings %}
environment:
{% for key, value in component.settings.items() %}
  - {{ key | upper }}={{ value }}
{% endfor %}
{% endif %}
```

## CLI surface

```bash
dps generate [PROJECT] -o DIR [--plugin-path DIR] [--strict-plugins]
```

| Exit code | Meaning |
|---|---|
| 0 | At least one artifact was produced (problems, if any, go to stderr). |
| 1 | Validation errors blocked generation, or nothing was generated at all. |

`-o DIR` is required. The directory is created if it does not exist and overwritten wholesale.
