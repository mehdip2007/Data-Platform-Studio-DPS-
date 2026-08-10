# ADR-0014: The frontend stack — Vite, React and TypeScript

## Status

Accepted - 2026-08-10.

## Context

M7 (Wizard) and M8 (Canvas) are both browsers. Until now DPS has been a Python workspace: the
model, the engines, the persistence layer and the HTTP API. The frontend is the first code in
the repository that is not Python, and the decision of what it is built in is the first decision
that has to be made — every other M7 decision (tooling, state, build, testing) is a consequence
of it.

`README.md` describes `frontend/` as "Next.js Wizard and Canvas" and names React Flow. The
maintainer has confirmed that line is *not* a commitment ([PRODUCT.md](../../../PRODUCT.md),
"Stack — Frontend"): the frontend stack was delegated to M7 and explicitly left open, to be
settled with an ADR rather than inherited as an assumption from a README table. This is that ADR.

Three forces shaped the decision.

1. **DPS is a local tool, not a site.** `dps serve` binds loopback by default, there is no
   authentication, and there is no hosted offering ([ADR-0013](ADR-0013-http-api.md)). The
   frontend's first and only deployment target for M7 is a developer's laptop, talking to a
   FastAPI server on `127.0.0.1`. Features whose value comes from a public deployment — server
   rendering, edge functions, SEO, a Node server between the browser and the API — have no use
   case here, and the cost they bring is real: a second runtime, a second process to manage, and
   a deployment story DPS does not have.

2. **The Canvas (M8) is coming, and it is a node graph.** React Flow is the library the README
   named, and it is a React library. Whatever the Wizard is built in, the Canvas will share it —
   PRODUCT.md's "one product, two levels" principle means one stack, not two. Choosing a stack
   now that cannot carry a node-graph editor later would force a rewrite at M8.

3. **The API is already built and committed** ([ADR-0013](ADR-0013-http-api.md)). The frontend
   is a consumer, not a peer. It makes one decision about how it reaches the API (proxy vs. CORS)
   and one about how it knows the response shapes (generated types vs. hand-written ones). Both
   are settled below.

## Decision

### The stack is Vite + React + TypeScript

`frontend/` is a Vite single-page application using React 19 and TypeScript (strict). It is not
a Next.js application. There is no server-side rendering, no Node server in production, and no
file-based routing framework — React Router handles navigation.

Vite is the dev server and the build tool. `vite build` produces static files; how they are
served in production (by `dps serve` or a separate static host) is deferred to a later
increment.

### The package manager is pnpm

`pnpm` 11, alongside `uv` for the Python workspace, and pinned to that major in CI. There is no
unifying build orchestrator (Nx, Turborepo); the two toolchains are coordinated through `make`
targets, matching the decision recorded in Phase 3 of the project's tech-stack discovery (no
cross-language orchestrator until real JS complexity demands one).

pnpm 11 refuses to run any dependency's install scripts unless that dependency is named, which is
the behaviour we want. `pnpm-workspace.yaml` grants exactly one - esbuild, which needs its
postinstall to select the right prebuilt binary:

```yaml
allowBuilds:
  esbuild: true
```

Worth knowing, because it is easy to conclude the opposite: pnpm 11 **renamed** this setting.
pnpm 10's `onlyBuiltDependencies` (a list) is silently ignored, and the `pnpm` key in
`package.json` is ignored with a warning. Both failure modes look identical - installs abort with
`ERR_PNPM_IGNORED_BUILDS` - which makes it appear that no targeted setting works and that the
blanket `dangerouslyAllowAllBuilds: true` is the only option. It is not, and that flag is not used
here: it would permit install scripts from every dependency in the tree, which is a supply-chain
surface taken on for the sake of one package.

### The dev server proxies to the API

Vite's dev server (`vite dev`, port 5173) proxies `/v1` to `127.0.0.1:8000` where `dps serve`
runs. This means the API needs **no CORS configuration**: from the browser's perspective every
request is same-origin. The "loopback by default, no auth" stance of ADR-0013 is unchanged; the
frontend does not widen the attack surface because it adds no network listener of its own in
production (it is static files).

During development there are two processes (`vite dev` and `dps serve`). That is the cost of the
proxy approach, and it is acceptable: it is a development-time concern only, and the alternative
(CORS on the API) would touch a server whose security stance is deliberately narrow.

### API response types are generated, with a drift check

`openapi-typescript` reads the committed [`docs/reference/openapi.json`](../../reference/openapi.json)
and emits `src/api/openapi.d.ts`. A `make frontend-api-types` target regenerates it, and
`make check-frontend` (and CI) runs it in `--check` mode, failing if the committed types have
drifted from the committed schema. This mirrors the `make schema-check` convention the Python
side already enforces for `project-model.schema.json` and `openapi.json` themselves: a committed
artifact is the source of truth, and a silent drift is a CI failure, not a surprise at runtime.

Hand-written types for the *project document* (the request body, which is the canonical model,
not an API type) live in `src/api/model.ts`, keyed off `project-model.schema.json` and the
committed example. The wire format is not invented here (ADR-0013); the types just describe it.

### State management is Zustand with Immer

The project document is deeply nested — `components[].ports[]`, `components[].secrets[]`,
`connections[]`, `environments[].variables`. Editing it through React's `useState` alone is
ergonomically punishing, and a form library oriented to flat fields does not fit. Zustand with
the Immer middleware gives ergonomic immutable updates of a single store: the draft project the
Wizard is building, plus the validation report that comes back from `/v1/validate`.

There is one store per concern (`projectStore`, `validationStore`), not one global god-store.
This matches the module-per-concept discipline the Python side follows.

### The accessibility target is WCAG 2.1 AA

PRODUCT.md flagged this as expensive to retrofit and therefore to be decided with the stack, not
after. The Wizard exists for the user who needs more scaffolding ([PRODUCT.md](../../../PRODUCT.md),
"Users"), so accessibility is a product requirement, not a courtesy. The target is WCAG 2.1 AA,
enforced statically by `eslint-plugin-jsx-a11y` and verified by keyboard-navigation and
screen-reader checks during development.

## Alternatives considered

**Next.js (App Router).** The README's mention. A full-stack React framework: file-based
routing, server components, a built-in API layer, SSR. Rejected for M7 because none of its
advantages apply to a loopback-bound local tool: there is no public URL to optimize for, no SEO
concern (the app is not indexed), no server rendering benefit (the first paint is not a metric
that matters on localhost), and no need for a Node server between the browser and FastAPI (which
would be a second runtime and a second process to manage for zero benefit). Next.js's strengths
are real for a public site; DPS is not one. If DPS ever ships a hosted offering, this decision
reopens — but that is explicitly not in scope ([PRODUCT.md](../../../PRODUCT.md), "Product
Purpose").

**Svelte / SvelteKit.** Smaller bundle, simpler reactivity model. Rejected: the ecosystem for
the M8 Canvas's specific need (a node-graph editor) is React-centric — React Flow is the
established library, and its Svelte equivalents are less mature. Choosing Svelte now would mean
either rewriting at M8 or accepting a second framework, both of which violate "one product, two
levels."

**Hand-rolled (no framework, lit-html or vanilla).** Maximum control, minimum dependency.
Rejected: the Wizard is a non-trivial form application with nested array state, conditional
rendering, and routing; the cost of a framework is paid back immediately in the M8 Canvas, which
is more complex still. The benefit of "no framework" is a smaller bundle, and bundle size is not
a constraint for a local tool.

**CORS on the API instead of a dev proxy.** Considered and rejected because it touches the API's
security surface (ADR-0013's loopback stance) for a development-time convenience. The Vite proxy
solves the same problem without the API learning that browsers exist.

## Consequences

- **Two toolchains in one repository.** `uv` for Python, `pnpm` for TypeScript. They do not
  depend on each other; `make` coordinates them. A contributor working only on the backend never
  installs Node; a contributor working only on the frontend never runs `uv sync`. CI runs both.
- **Two dev servers during frontend development.** `vite dev` (5173) and `dps serve` (8000). The
  README documents the two-terminal workflow. This is a development-time cost only.
- **The committed `openapi.json` is load-bearing for TypeScript, not just Python.** A change to
  the API that does not regenerate and commit the TypeScript types fails CI, the same way a
  change to the model that does not regenerate `project-model.schema.json` already does.
- **No SSR means no server-rendered loading state.** The browser downloads the bundle, then
  fetches from the API. For a local tool this is imperceptible; it would be a real cost for a
  public site, which is why the decision reopens if DPS ever has one.
- **`dps-core` continues to import nothing outward.** The frontend does not import Python; it
  talks to the API. ADR-0001 is unaffected — the frontend is an outer layer beyond even
  `dps-api`, and the dependency arrow is `frontend → API → core`, never the reverse.
- **WCAG 2.1 AA is now a constraint on every UI component.** `eslint-plugin-jsx-a11y` runs in CI;
  a PR that introduces an unlabeled input or a non-keyboard-navigable control does not pass. This
  is the right constraint for the Wizard's audience, and it is recorded here so it is not
  treated as a surprise in review.

## Future considerations

- **Production serving of the built frontend.** M7 increment 1 develops against `vite dev` only.
  How `vite build`'s output is served (static files from `dps serve`? a separate `dps serve
  --frontend`? a CDN for a hosted offering?) is deferred to a later increment or milestone. The
  Vite proxy is a development-time mechanism and does not exist in the built bundle.
- **A hosted offering would reopen this decision.** If DPS ever has a public deployment, SSR,
  edge functions and SEO become relevant, and the Vite SPA choice is revisited. That is not
  hinted at or planned ([PRODUCT.md](../../../PRODUCT.md)); it is recorded only because it is the
  condition that would reopen the ADR.
- **The Canvas (M8) shares this stack.** React Flow is a React library and slots into the same
  Vite application. A separate decision at M8 will cover the node-graph specifics (layout,
  persistence of canvas position, keyboard navigation of a graph); the *stack* is settled here.
- **Shared validation between client and server.** The frontend currently round-trips to the API
  for validation. If client-side pre-validation (e.g., catching a duplicate component id before
  the round trip) becomes worth the cost of duplicating a rule in TypeScript, the pattern for
  doing so is an open question — but the default is to validate on the server, because the server
  is the source of truth and a client-side duplicate drifts.
