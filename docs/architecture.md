# Architecture

## Overview

**More than Chess** is a minimal Python web service built on the standard library (`http.server`).

- **Application:** `app.py` serves HTTP on port `80` inside the container.
- **Endpoints:**
  - `GET /` — welcome message
  - `GET /health` — health check (used by CI for post-deploy verification)
- **Packaging:** Docker image built from `Dockerfile` (Python 3.11 slim base).

## Environments

Deployment is managed with Docker Compose using separate environment configs:

| Environment | Compose file | Container name | Host port | App port |
|---|---|---|---:|---:|
| Staging | `docker-compose.staging.yml` | `more_than_chess_staging` | 8080 | 80 |
| Production | `docker-compose.production.yml` | `more_than_chess_production` | 8081 | 80 |

Both environments pass `ENVIRONMENT` and `SECRET_KEY` via compose environment variables.

## CI/CD Pipeline (Woodpecker)

The pipeline is defined in `.woodpecker.yml` and runs the following steps in order:

1. **`build_and_test`** (`python:3.11-slim`)
   - Runs unit tests: `python test_unit.py`

2. **`deploy_staging`** (`docker:cli`, Docker socket mounted)
   - Stops existing staging stack (if any): `docker compose -f docker-compose.staging.yml down || true`
   - Builds and starts staging: `docker compose -f docker-compose.staging.yml up -d --build`

3. **`e2e_test`** (`alpine/curl`)
   - Waits for staging startup (`sleep 5`)
   - Verifies staging health endpoint: `curl -f http://host.docker.internal:8080/health`
   - Fails the pipeline if the health check does not succeed

4. **`deploy_production`** (`docker:cli`, Docker socket mounted)
   - Stops existing production stack (if any): `docker compose -f docker-compose.production.yml down || true`
   - Builds and starts production: `docker compose -f docker-compose.production.yml up -d --build`
   - Intended as a manual promotion step after successful staging verification (per repository README)

## Deployment Flow

`commit/push -> unit tests -> staging deploy -> staging health check (E2E) -> production deploy (manual promotion)`
