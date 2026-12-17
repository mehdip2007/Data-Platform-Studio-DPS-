# dps-deployment

Runs a validated, generated Data Platform Studio project with Docker Compose, behind a
`ComposeRunner` port. Used by `dps deploy`, `dps status` and `dps teardown`; the HTTP API does not
deploy. See `docs/deployment/` and ADR-0021.
