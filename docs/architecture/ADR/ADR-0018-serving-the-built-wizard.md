# ADR-0018 - `dps serve` serves the built Wizard

## Status

Accepted - 2026-12-15.

## Context

The Wizard runs today only as `pnpm dev` against `dps serve`: two processes, two ports, and Node
installed on the user's machine. The Vite dev proxy is what keeps the API free of CORS (ADR-0014),
and it does not exist in a production build. `vite build` produces static files and nothing serves
them.

ADR-0014 left the serving question open with two candidates: `dps serve` serving the bundle, or a
separate static host. PRODUCT.md settles which one matters: DPS is a local tool with no hosted
offering.

## Decision

### One process, one origin

```
dps serve --frontend frontend/dist
```

The API serves the built bundle from the same origin it serves `/v1` on. The browser talks
same-origin exactly as it does through the dev proxy, so there is still no CORS and nothing about
the API's loopback, no-auth stance changes - a static file adds no capability that `/v1` does not
already grant.

`$DPS_FRONTEND_DIR` is the environment equivalent, for the same reason `$DPS_DATABASE_URL` exists.

Without either, `dps serve` serves the API only, exactly as before. Serving a UI is opt-in, because
a server that silently stops serving one when a directory moves is worse than one that never did.

### Routing

- `/v1/...` is the API, matched first. An unknown `/v1` path is still the API's JSON 404, never the
  Wizard's HTML - a client that mistypes an endpoint must not receive a web page with a 200.
- `/docs` and `/v1/openapi.json` are unchanged.
- Any other path is a file in the bundle if one exists, and `index.html` otherwise, so the
  Wizard's client-side routes (`/wizard/components`) deep-link and survive a reload.

File lookups are confined to the bundle directory after resolving the path, the same discipline
manifest paths follow (`Manifest.resolve_path`). A path that escapes it is a 404.

The routes are excluded from the OpenAPI schema: they are not API, and the committed
`openapi.json` must not depend on whether a bundle was configured.

### A directory that is not a build fails at startup

If the directory has no `index.html`, `dps serve` refuses to start and says to run
`make frontend-build`. Starting anyway would serve a 404 at `/` and look like a broken Wizard rather
than a missing build.

### `--reload` and `--frontend` do not combine

`--reload` is development, and in development the frontend is the Vite dev server's job - with hot
module replacement that serving a stale bundle cannot offer. The combination is refused with that
explanation rather than half-honoured.

## Alternatives considered

**Bundle the build into the `dps-api` wheel and serve it by default.** The best eventual user
experience: `pip install` and `dps serve`, nothing else. Deferred, not rejected: nothing is
published to PyPI yet (ROADMAP), and wiring a pnpm build into a Python build backend is a release
engineering decision that should be made when there is a release. The `--frontend` flag is what a
packaged default would call internally.

**Auto-detect `frontend/dist` relative to the working directory.** Convenient from a checkout, and
surprising everywhere else - the result would depend on where the command was run from. Rejected
for explicitness; `make serve` supplies the path for the checkout case.

**A separate static server (`vite preview`, nginx).** Two origins, so either CORS on the API or a
proxy in front of both. That is the deployment story for a hosted DPS, which does not exist.

**`StaticFiles(html=True)` mounted at `/`.** Starlette's built-in serves files and `index.html`
for directories, but not a fallback for unknown paths, so a reload on `/wizard/review` would 404.
A small explicit route is clearer than subclassing it to add the fallback.

## Consequences

- **Using the Wizard needs Node only to build it**, not to run it: `make frontend-build` once, then
  `dps serve --frontend frontend/dist` (or `make serve`).
- **The dev workflow is unchanged.** `pnpm dev` and its proxy still work, and are still what to use
  while editing the frontend.
- **Hashed assets are served without long-lived cache headers.** Correct but not optimal; on
  loopback it does not matter.
- **The API package gains a small, opt-in responsibility** that is not API. It stays in one module
  (`dps.api.frontend`) so the routes that are API do not need to know.

## Future considerations

- Packaging the bundle into a distribution, and making `--frontend` the default when one is
  present - at the first PyPI release.
- `Cache-Control: immutable` for the hashed `assets/` directory, if DPS is ever served somewhere
  latency matters.
- A hosted DPS would reopen this, and ADR-0014's SPA-versus-SSR question with it.
