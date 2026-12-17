# Deployment - Sequences

## First deploy

```
User -> dps deploy analytics.yaml --env-file .env
CLI      -> load_project
Deployer -> Validator.validate          (errors? print them, exit 1)
         -> Generator.generate          (nothing? exit 1)
         -> write .dps/deploy/analytics/docker-compose.yml, .env.example
         -> required secrets vs env + .env  (missing? list them, exit 1)
         -> runner.available()          (no docker / no daemon? say which, exit 1)
         -> docker compose -p analytics --env-file .env up -d --remove-orphans
Compose  -> creates network, volumes, containers
CLI      <- "deployed analytics (2 services) - see: dps status analytics.yaml"
```

## Re-deploy after an edit

```
User edits analytics.yaml: bumps postgres version, removes the "bi" component
User -> dps deploy analytics.yaml
         ... same checks ...
Compose  -> recreates only "db" (its image changed)
         -> removes "bi" (orphan)
         -> keeps volume analytics_db-pgdata
```

## A refusal: a missing secret

```
User -> dps deploy analytics.yaml      (POSTGRES_PASSWORD not set)
Deployer -> ... validate, generate, write ...
         -> missing: POSTGRES_PASSWORD (needed by db)
CLI      <- "dps: cannot deploy, 1 secret has no value: POSTGRES_PASSWORD (db) ..."
            exit 1; no container started; .env.example written
```

## Readiness of DPS itself

```
Orchestrator -> GET /healthz  -> 200 ok                         (process only)
Orchestrator -> GET /readyz   -> repository.list_projects()
                              -> 200 ready | 503 not_ready + why
```
