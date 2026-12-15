# ADR-0017 - The technology catalog over HTTP

## Status

Accepted - 2026-12-15.

## Context

A component's `settings` belong to the plugin that provides its technology. The core never reads
them (ADR-0003); the plugin ships a JSON Schema for them, and the registry validates against it
through the `SettingsSchemaResolver` port (ADR-0006).

The Wizard cannot see any of that. It offers a free-text "Technology" box and no settings input at
all, so a beginner has to know which technologies are installed and type their settings as raw
YAML. Both answers already exist server-side - the registry knows every installed technology and
its settings schema - but no endpoint exposes them. The Wizard's limitations page has listed this as
blocked on "an endpoint that does not exist" since increment 1.

Two things make the shape of that endpoint a decision rather than a default:

1. **What the API is allowed to show.** The registry holds a whole `Manifest`: file paths, the
   Python capability module, template locations, shadowing information. ADR-0006 settled that the
   core sees a `TechnologyProfile` projection and never a manifest. An HTTP endpoint is a published
   interface, so exposing the manifest would publish the plugin format - including its file layout
   - to every client, and freeze it there.
2. **Who validates settings.** A JSON Schema in the browser is an invitation to validate it in the
   browser. That would be a second validator, in a second language, that can disagree with the
   `settings.schema` rule the server runs.

## Decision

### Two read-only endpoints, named for technologies, not plugins

```
GET /v1/technologies                -> { "technologies": [ TechnologySummary, ... ] }
GET /v1/technologies/{technology}   -> TechnologyDetail
```

```json
{
  "technology": "postgres",
  "category": "storage",
  "profile": "oltp",
  "settings_schema": { "type": "object", "properties": { ... } }
}
```

`TechnologySummary` is the same object without `settings_schema`, plus `has_settings_schema: bool`,
so a listing stays small however many plugins are installed.

The vocabulary is "technology" because that is what a component names in
`Component.technology`, and what the core's ports talk about. "Plugin" is the packaging; a client
choosing a value for a component field is choosing a technology.

### Built over the ports, not the registry

The routes depend on `TechnologyCatalog` and `SettingsSchemaResolver` - the two ports the
`Registry` already implements structurally - and on nothing else from the plugin SDK. The listing
is `technologies_in(category)` over every `StackCategory`; the detail is `profile_for` plus
`schema_for`. No new port method is needed, and the API cannot leak a manifest field because it
never holds a manifest.

An unknown technology is a `404 unknown_technology` in the standard error body, with
`detail.available` listing the installed ones - the same recovery shape `unknown_suggestion` uses
(ADR-0015).

### The schema is for rendering, the server is for validating

The Wizard renders a settings form from the schema: the right input for each property's type, the
property's `description` as help text, its `default` as a placeholder. It does **not** validate
against the schema. Constraints the form cannot express (`minimum`, `pattern`, `if`/`then`) are
reported by the server's `settings.schema` rule, through the same issue list as every other
problem, with the same four fields.

An empty input removes the key rather than writing the default. "Unset" means "the plugin's
default", and writing the default into the document would turn a plugin's choice into the
author's, silently, on every project the Wizard touches.

Properties whose schema the form cannot render (nested objects, `oneOf`, arrays of non-strings)
are shown as JSON text for that one property. The form degrades per property, not per component.

### Same surface rules as the operations

Read-only, stateless, no store. The routes live in their own module and import neither the
repository nor the engines.

## Alternatives considered

**Expose the manifest (`GET /v1/plugins/{name}`).** The richest answer and the least work. Rejected:
it publishes the manifest format, file paths included, as an HTTP contract, and ADR-0006's whole
reason for the `TechnologyProfile` projection was to keep that format free to change. A client
that needs a field the projection lacks is a reason to widen the projection, deliberately.

**Embed the schemas in the OpenAPI document.** Static, cached, and typed for free. Rejected: the
schemas depend on which plugins are installed on the machine running the server, and the committed
`openapi.json` is deliberately independent of that machine (its drift check would fail on any host
with a different plugin set).

**Validate settings in the browser with a JSON Schema library.** Instant feedback with no round
trip. Rejected for the same reason ADR-0015 rejected a TypeScript `applySuggestion`: two validators
drift, and the one users see would be the one that is not authoritative. Validate-on-edit (the same
increment) brings the server's answer within a debounce of the keystroke, which removes most of the
benefit.

**A generic form library driven by JSON Schema (react-jsonschema-form and similar).** Complete
coverage of the schema language. Rejected for now: a large dependency whose generated markup must
then be audited for WCAG 2.1 AA, and which validates client-side by default - the behaviour this
ADR rejects. The schemas plugins ship today are flat objects of scalars, which a small renderer
covers. Revisit if plugins start shipping schemas the renderer cannot handle.

## Consequences

**The Wizard can offer what is installed.** The Technology field becomes a choice among installed
technologies (free text still allowed, because an uninstalled technology is a validation issue the
user should be able to see, not a value the UI should forbid), and choosing one pre-selects its
category.

**Settings stop being invisible in the UI.** A beginner sees every setting the plugin offers, with
the plugin author's description, without reading the plugin.

**The catalog is fixed at server start.** The registry is built once (see `dps.api.dependencies`),
so a plugin installed while the server runs is not listed until it restarts. Same trade as the rest
of the API.

**Partial rendering is a real limitation.** A plugin whose settings are mostly nested objects gets a
form of JSON boxes. That is honest and functional, but not friendly.

**The listing is a second place the category vocabulary appears on the wire.** `category` is a
`StackCategory` value, already published by the project-model schema; nothing new is defined.

## Future considerations

- **Settings-schema `$ref` resolution.** The renderer ignores `$ref`. A plugin that factors its
  schema into shared definitions will see those properties as JSON boxes until it is resolved.
- **Exposing more of the profile** - templates available per target, whether the plugin carries
  rules - if a client (the Canvas, M8) wants to show it. That widens the projection, which is an
  ADR-0006 conversation first.
- **ETags on the catalog**, keyed on the registry's contents, if a client starts polling it.
