# Deployment - API

## Commands

| Command | Does |
|---|---|
| `dps deploy [FILE] [--dir DIR] [--env-file FILE] [--dry-run]` | Validate, generate into `DIR`, check secrets, `docker compose up -d --remove-orphans` |
| `dps status [FILE] [--dir DIR]` | `docker compose ps` for the project |
| `dps teardown [FILE] [--dir DIR] [--volumes]` | `docker compose down`; `--volumes` also deletes the data |

`FILE` defaults to `dps.project.yaml`. `DIR` defaults to `.dps/deploy/<project-name>`. The Compose
project name is always the DPS project name, so `status` and `teardown` find the right containers.

## Exit codes

| Code | When |
|---|---|
| 0 | Success (`--dry-run`: everything checked, nothing run) |
| 1 | No project file; the project has validation errors; nothing was generated; a secret is missing; Docker is not installed or its daemon is not running |
| other | `docker compose` itself failed - its exit code and stderr are passed through unchanged |

## Files written by `dps deploy`

```
.dps/deploy/<project>/
├── docker-compose.yml   regenerated on every deploy - do not edit
└── .env.example         every secret key the project names, with empty values
```

`.dps/` is git-ignored.

## HTTP

```
GET /healthz  -> 200 {"status": "ok"}
GET /readyz   -> 200 {"status": "ready", "checks": {"database": "ok" | "not configured"}}
              -> 503 {"status": "not_ready", "checks": {"database": "<why>"}}
```

Not under `/v1` and not in the OpenAPI schema (ADR-0022). There is no deploy endpoint (ADR-0021).

## Python

```python
from dps.deployment import Deployer, DockerComposeRunner, default_directory

deployer = Deployer(validator=validator, generator=generator, runner=DockerComposeRunner())
outcome = deployer.deploy(project, directory=default_directory(project.name), env=os.environ)
deployer.status(project.name, directory=..., env=os.environ)
deployer.teardown(project.name, directory=..., env=os.environ, volumes=False)
```

`outcome` is a `DeployOutcome`: `status` (`deployed`, `dry_run`, `invalid`, `nothing_generated`,
`missing_secrets`, `docker_unavailable`, `compose_failed`), the validation and generation reports,
the files written, the missing secrets (keys and components, never values), the command, and
Compose's output. `status` / `teardown` return a `ComposeOutcome`. It never raises for an expected refusal.
