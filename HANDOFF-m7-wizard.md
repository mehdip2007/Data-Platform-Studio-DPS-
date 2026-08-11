# Handoff — DPS M7 (the Wizard)

**Written:** 2026-08-10
**Repo:** `/Users/mehdip/PycharmProjects/Data Platform Studio(DPS)`
**Branch:** `m7-wizard` (increment 1 + increment 2, PR #7 open)

Read `AGENT.md` → `HANDOFF.md` → `CLAUDE.md` first; they are current as of the last commit and this
document does not repeat them.

---

## Where things stand

M7 increment 1 is complete. **Increment 2 is complete too**: recommendations (accept/apply),
generation (preview + download), persistence (save / load / version history), and the one API
endpoint the increment turned out to need.

Current gates: `make check` 816 Python tests; `make check-frontend` 125 frontend tests at 97% line
and 93% branch coverage; `pnpm build` succeeds; both committed schemas in sync.

### Committed on `m7-wizard`

| Commit | What |
|---|---|
| `dbfdd34` | `docs(wizard):` ADR-0014, `docs/wizard/` (the mandated six), living docs |
| `bce2656` | `feat(frontend):` Vite + React + TS scaffold, tooling, CI |
| `dfe1411` | `feat(frontend):` generated API client and project model types |
| `75a0c78` | `feat(frontend):` project builder store and validation state |
| `531e93c` | `feat(frontend):` guided wizard form and live validation feedback |
| `08faef1` | `test(frontend):` full wizard test coverage, bug fixes |
| `7a731dd` | `fix(frontend):` narrow the pnpm build grant, and say what validation does |
| `4370557` | `docs(wizard):` ADR-0015, the apply endpoint, and increment 2's documents |
| `34b145e` | `feat(api):` POST /v1/recommend/apply |

**Untracked and deliberately left alone** (pre-existing): `.claude/`, `.github/agents|hooks|skills/`,
`AGENT copy.md`, `claude_code_zai_env.sh`.

---

## The one decision that shapes everything

The frontend stack was explicitly undecided (PRODUCT.md: the README's "Next.js" line was *not* a
commitment). It was put to the user and answered: **Vite + React + TypeScript**. Full reasoning,
alternatives, and consequences are in
[`docs/architecture/ADR/ADR-0014-frontend-stack.md`](docs/architecture/ADR/ADR-0014-frontend-stack.md).
Don't re-derive it; read the ADR.

Increment 2 needed a **second** decision, and it is the one to read before touching the accept
loop: `/v1/recommend` hands a browser four display fields and drops the change they describe, so
applying a suggestion had to become a server operation. See
[`ADR-0015`](docs/architecture/ADR/ADR-0015-applying-a-suggestion.md). Its practical consequence is
rule 6 below.

Still out, deliberately: schema-driven component settings (needs an API endpoint that does not
exist), production build serving, autosave, batch apply.

Five structural rules the code encodes — breaking any of them means reopening ADR-0014, not working
around it:

1. The frontend imports no Python. It talks to the API over HTTP. `dps-core` continues to import
   nothing outward (ADR-0001).
2. The wire format is the canonical document. No frontend-specific project type (ADR-0003/0004). The
   draft in `projectStore` is the same shape `dps.project.yaml` serializes.
3. The dev server proxies `/v1` to `dps serve`. No CORS on the API (ADR-0013's loopback stance is
   unchanged).
4. API response types are generated from the committed `openapi.json`, with a drift check in CI.
5. The accessibility target is WCAG 2.1 AA, enforced statically by `eslint-plugin-jsx-a11y`.
6. **The frontend never computes a model change.** `recommendationStore.accept` posts to
   `/v1/recommend/apply` and hands the returned document to `projectStore.loadDocument`. A
   TypeScript `applySuggestion` would be a second definition of the model that does not re-run
   `Project.with_*`'s invariants (ADR-0003, ADR-0015).

---

## Next steps

1. **Merge PR #7.** No rebase needed — `m7-wizard` is off the latest `main` (which has M6 merged).
2. **Watch CI.** The frontend job runs on Node 22 + pnpm 11. The Python jobs now include the nine
   apply-endpoint tests.
3. **Then, in rough order of value:**
   - **Optimistic concurrency** on the API (compare-and-swap on `version_number`, `409` on
     mismatch). Now the oldest outstanding item by some distance: it was deferred from M6 for
     wanting a client to report conflicts to, and the Wizard is that client — it can now save, so
     two people editing one project can now silently lose each other's work. Sketch in
     `docs/api/future-work.md`; the contract test belongs in
     `tests/contract/project_repository.py` so it runs against every store.
   - **Validate on edit.** The Wizard validates on demand; ADR-0013's whole justification for the
     body-taking API was checking a draft as it changes. The API already supports it — this is a
     debounce and a `useEffect`, plus a decision about how noisy it should be while typing.
   - **Schema-driven component settings.** Still blocked on an endpoint exposing plugin settings
     schemas, which does not exist. That is a new API surface and needs its own ADR: the settings
     schema is a plugin's, reached through `SettingsSchemaResolver`, and the shape it should take
     over HTTP is not obvious.
   - **Batch apply** (`suggestion_ids: [...]`). Wanted the moment a project has ten mechanical
     gaps. Needs a partial-success response type.
   - **Autosave.** Deliberately not done: it would fill an append-only history with keystrokes, so
     it needs a retention decision first, not a timer.

---

## Traps that cost time in this session

- **Zustand selectors returning derived arrays cause infinite re-render loops.**
  `useProjectStore((s) => s.project.connections ?? [])` and
  `(s) => s.project.components.map(c => c.id).filter(Boolean)` create new array references on every
  store read, which React sees as a change, which triggers a re-render, which reads again — infinite
  loop. Fix: `useShallow` from `zustand/react/shallow` for any selector that returns a new array or
  object. This affected `ConnectionsStep` and `EnvironmentsStep`.

- **Controlled textarea for KEY=value parsing resets on each keystroke.** The variables editor in
  `EnvironmentsStep` was initially `value={...derived}` with `onChange={parse}`. Typing `L` fires
  onChange, the parser sees `L` (no `=`), produces `{}`, the component re-renders with
  `value={Object.entries({}).join("\n")}` = `""`, and the textarea is wiped. Fix: uncontrolled
  textarea with `defaultValue` + `onBlur` (parse only when the user leaves the field).

- **pnpm 11 renamed the install-script allowlist to `allowBuilds`.** Without a grant for esbuild,
  every `pnpm` command fails with `[ERR_PNPM_IGNORED_BUILDS]`. The trap is that the *old* ways of
  granting it fail silently and identically: pnpm 10's `onlyBuiltDependencies` (a list) in
  `pnpm-workspace.yaml` is ignored, and a `pnpm` key in `package.json` is ignored with a warning.
  Both look like "no targeted setting works", which is what motivated reaching for the blanket
  `dangerouslyAllowAllBuilds: true`. The correct, narrow form is a name -> bool map:

  ```yaml
  allowBuilds:
    esbuild: true
  ```

  Verified with a clean `rm -rf node_modules && pnpm install --frozen-lockfile`. `pnpm config list`
  is what surfaces the real key name.

- **Vitest 2.x depends on Vite 5** (type conflict with Vite 6 — `Plugin` types from two different
  Vite versions). Fix: use Vitest 3.x, which supports Vite 6.

- **`@types/node` is needed for `gen-api-types.ts`.** The script uses `node:fs`, `node:path`,
  `node:url`, and `process`. Without `@types/node` in devDependencies and `"node"` in `tsconfig.json`
  `types`, typecheck fails.

- **Project references in `tsconfig.json` require `composite: true` and emit.** The initial scaffold
  used `tsc -b` with a `tsconfig.node.json` reference, which failed because the referenced project
  had `noEmit: true`. Fix: simplify to a single `tsconfig.json` with `noEmit: true` and no
  references.

- **`vi.fn(() => ...)` infers zero parameters, so reading back `.mock.calls[0][0]` fails to
  typecheck** — while `pnpm test` passes, because vitest does not typecheck. Declare the params you
  intend to inspect: `vi.fn((_url: string, _init?: RequestInit) => ...)`. Worth knowing that
  `pnpm test` green does not imply `make check-frontend` green; `typecheck` is a separate gate.

- **An early return can swallow the thing the user most needs to read.** `SuggestionList` returned
  its "no suggestions" empty state before rendering the stale-suggestion notice — so a stale Accept
  that emptied the list showed "No suggestions" and no account of why the click did nothing. Caught
  by the loop test, fixed by hoisting the notice above the early return, and pinned with a
  regression test. Any component with both an empty state and a transient notice has this shape of
  bug available to it.

- **ESLint flat config needs `coverage/` in ignores.** After running `pnpm test:coverage`, the
  generated `coverage/` directory contains JS files that ESLint tries to lint. Fix: add `"coverage"`
  to the `ignores` array in `eslint.config.js`.

## Corrections already applied — do not reintroduce

- The README's layout table said `frontend/  Next.js Wizard and Canvas`. Corrected to
  `frontend/  the Wizard UI (Vite + React + TypeScript)`. The "Next.js" was never a commitment
  (PRODUCT.md).
- The README status banner said "M6 has landed its first increment" and "no HTTP API yet".
  Corrected to "M1-M6 complete, M7 in progress."

## Known warts

- **Coverage `functions` threshold is 70%, not 80%.** React components count as one function in v8
  coverage, but the function is "covered" by any render path. Lines (97%) and branches (93%) are the
  meaningful metrics for a UI. Functions now sits at 82%, comfortably clear, so the floor could be
  raised — left alone rather than tuned mid-increment.

- **`ReviewStep` now reads five stores and is the largest component in the app.** It is the
  composition point for the whole loop, so that is defensible, but it is the obvious candidate to
  split (a `ValidatePanel`, a `FixPanel`, a `PersistencePanel`) the next time something is added to
  it.

- **Accepting a suggestion costs three requests** — apply, validate, recommend — because the
  endpoints are single-purpose. Fine on loopback. `docs/api/future-work.md` records folding the
  post-apply report into the apply response as the compatible optimisation if it ever matters.

- **The YAML preview in `ReviewStep` is a minimal serializer, not the canonical codec.** It handles
  strings, numbers, booleans, arrays, and objects — enough to show the user what their project looks
  like. For the canonical output, the API's load/save round-trips through the Python codec. A future
  improvement is to fetch a canonical YAML from the API (it already serializes the document).

- **No production build serving story yet.** `vite dev` against `dps serve` is the only way to run
  the Wizard. How the built frontend is served (by `dps serve` itself? a separate static host?) is
  deferred to a later increment.

---

## Repo state notes

- **M6 is fully merged** (PR #6 — both increments). `main` has M1-M6. `m7-wizard` branches off the
  latest `main`.
- **Standing process rule from the user:** living documents and `docs/<module>/` are written
  **before** the milestone's code. This was followed here (commit `dbfdd34` is docs-only, before any
  scaffold). It is saved as a memory (`milestone-docs-before-code.md`).
- **Two-increment rhythm.** Like M6, M7 ships in two increments. Increment 1 is the teaching loop
  (design → validate → read the remedy). Increment 2 is the rest of the loop (recommend, generate,
  persist).

---

## Suggested skills

- **`verification-before-completion`** — before claiming the increment is done. `make check` AND
  `make check-frontend` are the gates; run both and read the output.
- **`finishing-a-development-branch`** — the branch is pushed and the PR is open. The next step is
  merge.
- **`requesting-code-review`** — the first non-Python code in DPS, with a new CI job and a new
  Makefile target family. Worth a review pass.

Do **not** reach for `brainstorming` on the frontend stack — that decision is made and recorded in
ADR-0014. Superseding it means a new ADR, never an edit to the old one. Likewise, do not brainstorm
the API shape — that is ADR-0013, settled in M6.
