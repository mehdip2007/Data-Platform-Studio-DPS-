# ADR-0021 - Deployment runs Docker Compose, from the CLI only

## Status

Accepted - 2026-12-18.

## Context

M5 made a project into a `docker-compose.yml` (ADR-0011). M9 is "incremental, Docker-first
deployment": the step from a file a user could run to a platform that is running. Three questions
made it a decision rather than a default:

1. **Who runs Docker?** Deploying means starting containers - executing a program on the user's
   machine with the authority of whoever runs it. DPS has two front doors, the `dps` command and the
   HTTP API. The API has no authentication of any kind (ADR-0013); `dps serve` binds loopback by
   default precisely because anyone who reaches the port can read, overwrite and delete every
   project. An endpoint that starts containers would turn that into "anyone who reaches the port can
   run images on this machine".
2. **Where do secrets come from?** The model holds secrets as references only (ADR-0003); the
   generated file contains `POSTGRES_PASSWORD=${POSTGRES_PASSWORD}` and nothing else. Something has
   to supply the values at deploy time, and it must not be the project file, the store, or a log.
3. **What does "incremental" mean?** Re-deploying after an edit should change what changed, not tear
   the platform down and lose its data.

## Decision

### Deployment is a CLI command; the API and the UIs do not deploy

```
dps deploy   [FILE] [--dir DIR] [--env-file FILE] [--dry-run]
dps status   [FILE] [--dir DIR]
dps teardown [FILE] [--dir DIR] [--volumes]
```

Nothing in `dps-api` starts, stops or inspects a container. The Wizard and Canvas keep ending at
"generate and download". Running Docker is something the person at the terminal asks for, by name,
with their own authority. Adding it to the API is a separate decision that needs authentication
first.

### A new package, `dps-deployment`, behind a port

- `dps-deployment` depends on `dps-core` and `dps-generation`, like the other engines, and never on
  the CLI or the API.
- It talks to Docker through a **`ComposeRunner` protocol** declared in the package (`up`, `ps`,
  `down`). The real implementation runs the `docker compose` command line with an argument list -
  never a shell string - and returns its exit code and output. Tests inject a fake; nothing in the
  test suite needs Docker.
- The CLI is the composition root that wires the real runner.

Docker is reached through its command line, not the Docker SDK for Python: the `docker compose`
plugin is what users already have and what the generated file is written for, and the SDK does not
implement Compose.

### Every deploy validates and generates first

`dps deploy` runs the same gate as `dps generate` (ADR-0011): a project with validation errors is
refused, exit 1, with the issues printed. It then writes the artifacts into the deployment directory
(default `.dps/deploy/<project-name>/`) and runs Compose there. There is no way to deploy a file that
DPS did not just generate from a valid model.

### Secrets: checked before anything starts, never written by DPS

Before running Compose, `dps deploy` collects every `SecretRef` in the project and checks that each
key has a value, either in the process environment or in the `--env-file` (dotenv format, read by
Compose itself via `--env-file`). A missing secret refuses the deploy with the list of missing keys
and the components that need them - not a half-started platform with an empty password.

DPS never writes a secret value anywhere. It writes a `.env.example` listing the keys and their
descriptions, with empty values, so a user knows what to supply. It never prints a value.

### Incremental by default

`dps deploy` runs `docker compose -p <project> up -d --remove-orphans`. Compose already compares
each service with what is running and recreates only what changed; `--remove-orphans` removes a
service whose component was deleted from the model. Named volumes survive re-deploys.

`dps teardown` runs `down`, and only removes volumes with `--volumes` - data is not deleted by
default.

The Compose project name is the DPS project name (already a slug), so `dps status` and `dps
teardown` find the same containers from any directory.

### Failures are named, not passed through

| Situation | Exit | Message names |
|---|---|---|
| Docker CLI not installed | 1 | how to install, and that `dps generate` works without it |
| Docker daemon unreachable | 1 | that the daemon is not running |
| Validation errors | 1 | the issues, as `dps validate` prints them |
| Missing secrets | 1 | each key, and the component that needs it |
| Compose failed | Compose's code | Compose's own stderr, unedited |

`--dry-run` does everything except run Compose: validate, generate, check secrets, and print the
command that would run.

## Alternatives considered

- **Deploy from the API, with Deploy buttons in the UIs.** The friendliest option, and the wrong one
  while the API is unauthenticated: it would make the loopback-only advice the only thing between a
  network and arbitrary container execution. Rejected until authentication exists.
- **Docker SDK for Python.** Typed and in-process, but it does not implement Compose; DPS would have
  to re-implement service ordering, volume creation and recreation logic that Compose already gets
  right. Rejected.
- **Generate a bundle and stop** (a README with the commands to run). Safest, but it leaves the
  user to get secrets, project names and orphan handling right by hand every time, which is the work
  a deployment engine exists to do. Rejected as the whole of M9; `--dry-run` covers the "show me"
  need.
- **Writing secrets into a generated `.env`.** Convenient, and a plaintext secret on disk that DPS
  created and the user did not ask for. Rejected (ADR-0003's rule is that DPS handles references).
- **Helm / Kubernetes in M9.** ADR-0011 deferred Helm to M9. It is deferred again: Compose is the one
  target that runs on a laptop, and a second target before the first is solid would double the
  surface. It returns as its own `ComposeRunner`-like port when it is built.

## Consequences

- A new distribution, `dps-deployment`, with the 90% coverage floor like the rest.
- The test suite stays Docker-free. The real runner's argument construction is unit-tested; the fact
  that Docker accepts those arguments is not, and is verified by hand (`docs/deployment/`).
- `dps deploy` writes into `.dps/` in the working directory, which is git-ignored.
- Deploying from the UI is not possible. A UI user generates, downloads, and runs `docker compose`
  themselves - or uses the CLI.

## Future considerations

- Deploy from the API once authentication exists - its own ADR.
- Waiting for health: `up --wait` once every plugin template declares a healthcheck.
- Helm, and remote Docker contexts.
- A deployment history (what was deployed when, from which saved version), tied to the version
  store.
