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
- [ ] `dps-deployment` package + tests
- [ ] CLI commands + tests
- [ ] Health endpoints + tests; reserve paths in the frontend fallback
- [ ] Gates: `make check`, `make check-frontend`
- [ ] Close-out docs; push; PR

## Traps

- The suite must not need Docker: inject a fake runner everywhere.
- A new workspace member needs: root `pyproject.toml` (deps, members, sources, mypy path/files),
  the Makefile per-package coverage loop.
- Never print a secret value, even in `--dry-run`.
