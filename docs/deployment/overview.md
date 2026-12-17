# Deployment - Overview

`dps deploy` takes a project from a file to a running platform on your machine, with Docker Compose
([ADR-0021](../architecture/ADR/ADR-0021-deployment-from-the-cli.md)).

```bash
export POSTGRES_PASSWORD=change-me          # or put it in a .env file and pass --env-file
dps deploy dps.project.yaml                 # validate → generate → check secrets → compose up
dps status dps.project.yaml                 # what is running
dps teardown dps.project.yaml               # stop it; add --volumes to delete its data too
```

Every deploy validates the project first and refuses one with errors, exactly as `dps generate`
does. It then writes the generated files into `.dps/deploy/<project>/` and runs
`docker compose -p <project> up -d --remove-orphans` there. Re-running it after an edit changes only
what changed; a component you removed is stopped; your volumes are kept.

## Secrets

The project only *names* its secrets (`SecretRef`). Before anything starts, `dps deploy` checks that
every named secret has a value, in your environment or in the `--env-file` you pass. If one is
missing, nothing starts, and you are told which key and which component needs it. DPS writes a
`.env.example` next to the generated compose file listing every key with empty values; it never
writes or prints a value.

## Seeing what would happen

```bash
dps deploy --dry-run
```

validates, generates, checks secrets, and prints the `docker compose` command - without running it.
No Docker needed.

## Where it can be used from

Only the CLI. The HTTP API, the Wizard and the Canvas do not deploy: the API is unauthenticated, and
an endpoint that starts containers would let anyone who reaches the port run images on your machine.
From the UIs, generate and download the compose file, or use the CLI.

## Health of DPS itself

`dps serve` now answers `GET /healthz` (the process is up) and `GET /readyz` (it can reach its project
store) - see [ADR-0022](../architecture/ADR/ADR-0022-health-endpoints.md).

## Where to go next

- [api.md](api.md) - the commands, flags, exit codes, and the Python API
- [architecture.md](architecture.md) - the package, the `ComposeRunner` port, and why
- [sequence.md](sequence.md) - what happens on deploy, re-deploy, and a refusal
- [limitations.md](limitations.md) and [future-work.md](future-work.md)
