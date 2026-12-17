# Deployment - Future Work

- **Deploy from the API and UIs** - after authentication exists, as its own ADR.
- **Wait for health** - `up --wait` once templates declare healthchecks; a deploy that waits until
  the platform is actually up.
- **Deployment history** - which saved version (`version_number`) was deployed, when, and by which
  command; tied to the version store.
- **Helm** - a second target behind its own runner port.
- **Remote Docker contexts** - deploying to a machine other than this one.
- **A `ping()` on the project store** if `/readyz`'s `list_projects()` becomes expensive (ADR-0022).
