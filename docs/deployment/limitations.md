# Deployment - Limitations

## The CLI only

The API, Wizard and Canvas cannot deploy. That is deliberate while the API has no authentication
(ADR-0021).

## Docker Compose only, on this machine

No Helm/Kubernetes, no remote Docker contexts, no cloud targets.

## "Deployed" means "Compose accepted it", not "healthy"

`dps deploy` returns when `docker compose up -d` returns. A container that starts and then crashes
shows up in `dps status`, not as a failed deploy. Waiting for health needs every plugin template to
declare a healthcheck.

## Only what plugins can render is deployed

A component whose technology has no Compose template is skipped by generation and reported, as with
`dps generate`; it is not deployed. The reference plugins are `postgres` and `dbt`.

## The real runner is not exercised by the test suite

The suite injects a fake runner so it needs no Docker. That DPS builds the right `docker compose`
arguments is tested; that Docker accepts them is checked by hand (see the README's "Testing
deployment" section).

## No deployment history

DPS does not record what was deployed when, or from which saved version.
