# Wizard - Architecture

## Where it sits

```
                 Browser (Vite dev :5173)
                          |
                   React SPA (the Wizard)
                  /       |         \
        projectStore  validationStore  api/client
                          |                |
                     Zustand + Immer     fetch
                          |                |
                 +-----------------------------+
                 |     Vite dev proxy /v1     |   <- dev only; not in the build
                 +-----------------------------+
                          |
                 FastAPI (loopback :8000)
                 +-----------------------------+
                 |           dps.api           |   <- composition root
                 +-----------------------------+
                  /      /        \        \
       dps.validation  dps.recommendation  dps.generation  dps.backend
                  \      \          /        /
                   +-----------------------------+
                   |           dps.core          |   <- imports nothing outward
                   +-----------------------------+
```

The Wizard is the outermost layer. It imports no Python; it talks to the API over HTTP. The
dependency arrow is `frontend → API → core`, never the reverse. ADR-0001 is unaffected — the
Wizard does not even know `dps-core` exists.

## One stack, recorded

The frontend stack is Vite + React + TypeScript, with pnpm for packages and Zustand + Immer for
state. The reasoning is in [ADR-0014](../architecture/ADR/ADR-0014-frontend-stack.md); the short
version: DPS is a local tool, not a site, so the stack is the thinnest one that carries a
node-graph editor (M8's Canvas) without a rewrite.

## The dev proxy, and why there is no CORS

```
src/api/client.ts          -> fetch("/v1/validate", ...)
vite.config.ts (dev only)  -> proxy "/v1" to "http://127.0.0.1:8000"
dps serve                  -> listens on 127.0.0.1:8000, no CORS headers
```

From the browser's perspective every request is same-origin. The API never learns that browsers
exist, which is exactly what ADR-0013's "loopback by default, no auth" stance wants. The proxy
exists in development only — `vite build` produces static files, and `dps serve --frontend DIR`
serves them from the API's own origin, so production is same-origin too
([ADR-0018](../architecture/ADR/ADR-0018-serving-the-built-wizard.md)).

## State: one store per concern

```
src/state/
├── projectStore.ts        the draft project document (the thing being built)
├── validationStore.ts     the validation report + loading state
├── recommendationStore.ts the suggestions, and accepting one
├── generationStore.ts     the rendered artifacts
├── persistenceStore.ts    saved versions, and the project list
├── technologyStore.ts     installed technologies and their settings schemas (increment 3)
├── useAutoValidate.ts     validate-on-edit: debounce, latest-request-wins (increment 3)
└── useAcceptSuggestion.ts the accept loop: apply on the server, re-validate, re-suggest
```

`technologyStore` holds what the *server* has installed, fetched once and cached per technology. It
never touches the draft. The settings schema it holds is used to render `SettingsForm`; nothing in
the frontend validates against it (ADR-0017).

`useAutoValidate` is mounted once, in `AppLayout` - the chrome the Wizard and the Canvas share - so
it runs whichever view or step is showing. On every new draft object it clears the
suggestion and generation stores (both describe the previous draft) and restarts a debounce timer.
`validationStore.validate` tags each request with a sequence number and drops any response that is
not the newest, so a slow answer can never overwrite a fresher one.

The last three arrived with increment 2 and follow the same rule as the first two: each holds one
answer the API gave about the draft, none of them holds the draft. Only `projectStore` does, and it
is the only one a step writes to directly.

## The Review step's jobs are shared components

Suggesting fixes, generating and saving are needed by both the Wizard and the Canvas, so each is
one component over the shared stores rather than one implementation per view (ADR-0020):

```
src/components/
├── SuggestedFixes.tsx    SuggestFixesButton + SuggestedFixesResults, or SuggestedFixes (both)
├── GenerationPanel.tsx   GenerateButton + GenerationResults, or GenerationPanel (both)
└── SavePanel.tsx         SaveButton + SaveResults, or SavePanel (both)
```

Each splits into an action and its results because the Review step keeps its four buttons in one
row and lays the results out below, while the Canvas stacks each whole section in its side panel.
`useAcceptSuggestion` holds the one accept sequence, so both views run exactly the same steps.

`recommendationStore.accept(id)` is the one that would be tempting to get wrong. It does **not**
mutate the draft itself — it posts the draft and the id to `/v1/recommend/apply`, receives a
derived document, and hands that to `projectStore.replace()`. The model derivation happens in
Python, once, with the invariants `Project.with_*` enforces (ADR-0015). A TypeScript
`applySuggestion` would be a second definition of the model, which is what ADR-0003 exists to
prevent.

`projectStore` holds the draft in the shape of the canonical document — `components[]`,
`connections[]`, `environments[]`, and the top-level metadata. It is a Zustand store with the
Immer middleware, because the document is deeply nested and Immer makes updating
`components[2].ports[0].host_port` ergonomic without manual spread. The store exposes
`toDocument()`, which produces the exact wire format the API expects.

`validationStore` holds the most recent `ValidateResponse` and a `loading` flag. It is separate
from the project store because the report is *derived* — it is the API's answer to a question
about the draft, not a part of the draft itself.

There is no global god-store. One store per concern matches the module-per-concept discipline the
Python side follows.

## Generated types, with a drift check

```
docs/reference/openapi.json   (committed, the source of truth)
        |
        v
scripts/gen-api-types.ts      runs openapi-typescript
        |
        v
src/api/openapi.d.ts          (committed, GENERATED)
```

The API response shapes the Wizard codes against are generated from the committed OpenAPI schema,
not hand-written. A `make frontend-api-types` target regenerates them, and CI runs it in
`--check` mode — a change to the API that does not regenerate and commit the TypeScript types
fails, the same way a change to the model that does not regenerate `project-model.schema.json`
already does.

The *project document* types (the request body — the canonical model, not an API type) live in
`src/api/model.ts`, hand-keyed off `project-model.schema.json` and the committed example. The wire
format is not invented here (ADR-0013); the types just describe it.

## Steps as routes

```
src/wizard/
├── WizardLayout.tsx        step nav, progress, prev/next, focus management
└── steps/
    ├── ProjectMetaStep.tsx   name, display_name, description, version
    ├── ComponentsStep.tsx    add/edit/remove components
    ├── ConnectionsStep.tsx   source → target, role
    ├── EnvironmentsStep.tsx  name, kind, variables
    └── ReviewStep.tsx        YAML preview + Validate
```

React Router gives each step a URL, so the browser's back button works and a step is deep-linkable.
The `WizardLayout` is the chrome — step navigation, a progress indicator, and focus management on
step change (the accessibility requirement from ADR-0014).

## What it refuses to do

- **It does not import Python.** The Wizard knows the API, not the model. A local function that
  validates without the round trip would duplicate a rule and drift; the server is the source of
  truth.
- **It does not invent a project type.** The draft in the store is the canonical document, the
  same shape the API accepts and `dps.project.yaml` serializes. A second definition of a project
  is a second thing to keep in sync (ADR-0004).
- **It does not render issues as one block of text.** Each `Issue` is four fields — rule,
  severity, message, remedy — rendered separately. Teaching is a product function
  ([PRODUCT.md](../../PRODUCT.md)), and a beginner learns the domain from these fields.
- **It does not save during validation.** The draft the Review step validates has never been
  written anywhere, because the operations surface stores nothing (ADR-0013). Persistence is a
  separate surface and a later increment.

## Accessibility is structural

WCAG 2.1 AA is the target ([ADR-0014](../architecture/ADR/ADR-0014-frontend-stack.md)).
`eslint-plugin-jsx-a11y` runs in CI; a PR that introduces an unlabeled input or a
non-keyboard-navigable control does not pass. The Wizard is for the user who needs scaffolding,
and a scaffolding tool that a screen reader cannot read has failed its first user.

## Request flow

```
user edits a field
  -> projectStore action (Immer draft update)
  -> Review step: user clicks Validate
  -> validationStore.validate(projectStore.toDocument())
  -> api/client.ts: POST /v1/validate { project: <document> }
  -> Vite proxy (dev) or same-origin (prod) -> FastAPI
  -> ValidateResponse
  -> validationStore receives the report
  -> IssueList renders each Issue as an IssueCard
```

The document crosses the boundary exactly once, in each direction. The store is the single source
of truth for the draft; the API is the single source of truth for whether it is valid.
