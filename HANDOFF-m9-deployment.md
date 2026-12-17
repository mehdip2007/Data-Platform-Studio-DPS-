# Handoff scratchpad - M9 deployment, increment 1

Branch `m9-deployment`, stacked on `m8-increment-2` (PR #11). Delete this file once it merges.

## Scope

- `dps-deployment` (new distribution): `ComposeRunner` port, `DockerComposeRunner`, secret checks,
  `Deployer`.
- CLI: `dps deploy [FILE] [--dir] [--env-file] [--dry-run]`, `dps status`, `dps teardown [--volumes]`.
- API: `GET /healthz`, `GET /readyz` (outside `/v1`, not in OpenAPI).
- Decisions: ADR-0021 (CLI only, Compose CLI via subprocess, secrets checked never written,
  incremental `up -d --remove-orphans`), ADR-0022 (liveness vs readiness).

## Status

- [x] Docs-first commit (ADRs, `docs/deployment/`, living docs)
- [x] `dps-deployment` package + tests (100% branch coverage)
- [x] CLI commands + tests (`dps.cli.deploy`, wired in `main.py` with a `runner=` seam)
- [x] Health endpoints + tests (registered before the frontend fallback, so never shadowed)
- [x] Gates: `make check` (927 passed), `make check-frontend` (258 passed)
- [x] Close-out docs; push; PR
- [ ] **Unverified:** a real `docker compose up` / `ps` / `down` - no Docker on the dev machine

## Decisions made during implementation

- `available()` probes three things in order: `docker` on PATH, `docker info`, `docker compose
  version`, with a 15 s timeout on each probe.
- Every Compose call passes `-p <name>` and, when the generated file exists, `-f <absolute path>`;
  `status`/`teardown` fall back to the cwd if the deploy directory was deleted.
- `teardown` always passes `--remove-orphans`.
- `/readyz` reports the exception *type* only, never its message (which can carry a DSN).

## Traps

- The suite must not need Docker: inject a fake runner everywhere.
- A new workspace member needs: root `pyproject.toml` (deps, members, sources, mypy path/files),
  the Makefile per-package coverage loop.
- Never print a secret value, even in `--dry-run`.
