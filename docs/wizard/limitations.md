# Wizard - Limitations

What the Wizard deliberately does not do in increment 1, and why. Read this before assuming
something is broken — most of what is "missing" is deferred with a reason.

## No generation (M7 increment 2)

The Wizard can design and validate an architecture, but it cannot generate Docker Compose from it
yet. `/v1/generate` is built and the client is typed, but the UI for showing artifacts is the next
increment. To generate today, use the CLI: `dps generate project.yaml -o out/`.

## No persistence (M7 increment 2)

A draft lives in the browser. Closing the tab loses it. There is no save, load, or version history
UI — the persistence endpoints (`/v1/projects/...`) are typed in the client but not wired to any
view. The user can still save a project by copying the YAML preview from the Review step into a
file and running `dps projects save`, but the Wizard does not do that for them yet.

This is deliberate: the operations surface (validate, recommend, generate) and the persistence
surface (save, load) are separate concerns (ADR-0013), and increment 1 is the operations half.

## No recommendations (M7 increment 2)

The Review step shows validation issues but does not offer one-click fixes. `/v1/recommend` is
built and typed, but the accept/apply UI is the next increment. The remedy text on each issue card
still tells the user what to do — they just apply it by hand.

## No schema-driven component settings

A component's `settings` are plugin-defined (each plugin ships a JSON Schema for its settings). In
increment 1, the Components step captures the structural fields (id, technology, category,
version, display_name, description) but offers only a free-form fallback for `settings`, `ports`,
`volumes`, and `secrets`. Proper schema-driven settings forms — where the Wizard fetches a
plugin's settings schema and renders the right inputs — are an increment-2 concern, because they
depend on a way to ask the API "what plugins are installed and what do their settings look like,"
which does not exist yet.

The consequence: a user can build a project that validates against the model's structural rules,
but they cannot yet fill in a plugin's specific settings through the UI. They can still paste a
complete component (with settings) into the YAML and the Wizard will carry it through.

## No production build serving

`vite dev` against `dps serve` is the only way to run the Wizard today. How the built frontend
(`vite build`'s static output) is served — by `dps serve` itself, by a separate static server, or
otherwise — is deferred. The Vite dev proxy is a development-time mechanism and does not exist in
the built bundle.

## No authentication

The Wizard talks to an unauthenticated, loopback-bound API (ADR-0013). There is no login screen,
no user model, and no multi-tenancy. **Until authentication lands, the API must not face a network
you do not control.** `dps serve` binds loopback by default for that reason, and the Wizard
inherits the constraint.

## No offline mode

The Wizard needs the API server running to validate. There is no in-browser validation engine —
that would mean duplicating the rules in TypeScript, and a duplicate drifts. The trade-off is
simplicity and correctness at the cost of requiring the server; for a local tool, that is the
right trade.

## No Canvas

The Wizard is a guided form for beginners. The free-form node-graph Canvas for experienced users
is M8, sharing the same stack and the same model ([ADR-0014](../architecture/ADR/ADR-0014-frontend-stack.md)).
A growing user who finds the form limiting is the user M8 is for; until then, the Wizard is the
only UI.
