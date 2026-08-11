# Wizard - Limitations

What the Wizard deliberately does not do, and why. Read this before assuming something is broken —
most of what is "missing" is deferred with a reason.

## Applying a fix costs a round trip

**Accept** posts the draft and the suggestion id to `/v1/recommend/apply` and waits for the derived
project. It does not edit the draft locally and reconcile later.

That is the point rather than a shortcut: the derivation runs once, in Python, with the invariants
`Project.with_*` enforces. A TypeScript copy would be a second definition of the model (ADR-0003)
and would not re-run those invariants. On loopback the round trip is a few milliseconds.

Two consequences that read as bugs and are not (ADR-0015):

- **A suggestion accepted after an unrelated edit may 404.** Ids are computed from the project they
  were proposed for. The Wizard refreshes the list in place when this happens rather than showing
  the error.
- **Accepting the same suggestion twice fails the second time.** The first apply closed the gap, so
  it is no longer proposed.

## One suggestion at a time

There is no "accept all". Ten mechanical gaps means ten clicks, each with its own round trip and
re-validation. Batch application needs a partial-success response shape the API does not have yet;
it is in [the API's future work](../api/future-work.md).

## Generated artifacts are previewed and downloaded, not written

`/v1/generate` returns artifacts in the response body, and the browser cannot write to a chosen
directory. The Wizard shows them and offers a download. To write a tree onto disk, use the CLI:
`dps generate project.yaml -o out/`.

## A conflict has to be resolved by hand

Every save appends a version (ADR-0012). The Wizard shows both numbers — the author's `version`
string and the repository's `version_number` — because they are not the same thing and the first is
not unique.

The Wizard now tracks the version its draft came from and sends it as `If-Match`, so a save that
would silently revert someone else's is refused rather than accepted (ADR-0016). What it does with
the refusal is limited: it tells you which version to load and offers to load it. **Loading
replaces what is on screen**, so a user with unsaved edits has to copy them out first — the Wizard
says so in the conflict message rather than leaving it to be discovered.

There is no merge, no diff, and no three-way resolution. Those need typed project diffing, which
does not exist yet.

## A draft still lives only in the browser

Persistence is now wired, but nothing autosaves. Closing the tab before pressing Save loses the
draft. Autosave would fill an append-only history with keystrokes, so it needs a decision, not just
a timer.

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
