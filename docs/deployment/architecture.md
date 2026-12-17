# Deployment - Architecture

## Where it sits

```
dps-deployment/src/dps/deployment/
├── __init__.py
├── runner.py      ComposeRunner protocol, ComposeResult, DockerComposeRunner (the real one)
├── secrets.py     which secret keys a project needs; which are missing; .env.example
└── deployer.py    Deployer: validate → generate → write → check secrets → run
```

`dps-deployment` depends on `dps-core`, `dps-validation` and `dps-generation`. The CLI depends on
it; nothing else does. The API does not (ADR-0021).

## The runner port

```python
class ComposeRunner(Protocol):
    def available(self) -> str | None: ...  # None if usable, else why not
    def run(self, args: Sequence[str], cwd: Path, env: Mapping[str, str]) -> ComposeResult: ...
```

`DockerComposeRunner` calls `subprocess.run(["docker", "compose", *args], cwd=..., env=...)` with
an argument list (never `shell=True`) and captures output. `available()` checks that the `docker`
binary exists (`shutil.which`), that `docker info` succeeds, and that `docker compose version`
succeeds, and says which one failed. `which` and `run` are constructor arguments, so its decisions
are tested without Docker.

Tests use a fake runner that records the arguments it was given and returns a scripted result, so
the suite needs no Docker.

## The deployer

`Deployer` holds a validator, a generator and a runner. `deploy` does, in order, stopping at the
first refusal:

1. validate - errors → `invalid`
2. generate - no artifacts → `nothing_generated`
3. write the artifacts and `.env.example` into the directory
4. check secrets against the environment and the env file → `missing_secrets`
5. dry run → `dry_run` with the command it would have run
6. runner available? → `docker_unavailable`
7. `compose -p <name> [--env-file F] up -d --remove-orphans` → `deployed` or `compose_failed`

Files are written before the secrets check so that a refused deploy still leaves the
`.env.example` telling the user what to fill in.

`status` and `teardown` skip validation: they act on what is running, which may be from an older
version of the file.

## Secrets

`required_secrets(project)` returns `(key, component_id, description)` for every `SecretRef`. A key
is satisfied if it is a non-empty variable in the process environment or a non-empty `KEY=value`
line in the env file. The env file is parsed only to *check presence* - Compose reads it for real.
No value is ever stored, logged or returned.

## Health endpoints

`dps-api/src/dps/api/routes/health.py` - `/healthz` and `/readyz`, registered without the `/v1`
prefix and with `include_in_schema=False`. The frontend fallback reserves both paths (ADR-0022).
