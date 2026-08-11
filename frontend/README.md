# DPS Wizard

The Wizard is Data Platform Studio's guided UI for beginners — a form-driven interface that
assembles a Canonical Project Model document and validates it through the HTTP API.

This is the first non-Python code in DPS. The stack is Vite + React + TypeScript, settled in
[ADR-0014](../docs/architecture/ADR/ADR-0014-frontend-stack.md).

## Prerequisites

- [Node.js](https://nodejs.org/) 22+
- [pnpm](https://pnpm.io/) 11+ (`npm install -g pnpm`)
- A running DPS API server (`uv run dps serve` on port 8000)

## Getting started

```bash
pnpm install        # install dependencies
pnpm dev            # start the dev server on http://localhost:5173
```

The dev server proxies `/v1` to `127.0.0.1:8000`, so start `dps serve` in another terminal first.

## Commands

| Command | What it does |
|---|---|
| `pnpm dev` | Start the Vite dev server (port 5173) |
| `pnpm build` | Type-check and build for production |
| `pnpm lint` | ESLint (includes jsx-a11y for WCAG 2.1 AA) |
| `pnpm typecheck` | TypeScript strict type check |
| `pnpm test` | Run the test suite (Vitest) |
| `pnpm api-types` | Regenerate types from `docs/reference/openapi.json` |
| `pnpm api-types:check` | Fail if committed types have drifted |

Or from the repo root: `make check-frontend` runs lint, typecheck, test, and the drift check.

## Documentation

- [docs/wizard/](../docs/wizard/overview.md) — the six-document module set
- [ADR-0014](../docs/architecture/ADR/ADR-0014-frontend-stack.md) — frontend stack decisions
