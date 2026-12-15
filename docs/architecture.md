# Architecture

## Overview
This repository is a small Python web service containerized with Docker and deployed through a Woodpecker CI pipeline (`.woodpecker.yml`).

- Application: `app.py` (served on container port `80`)
- Container image: built from `Dockerfile` (Python 3.11 slim)
- Environments: staging and production via Docker Compose

## CI/CD Pipeline
Pipeline definition: `.woodpecker.yml`

### 1. `build_and_test` (unit tests)
- Image: `python:3.11-slim`
- Runs: `python test_unit.py`
- Purpose: validate basic application logic before deployment.

### 2. `deploy_staging`
- Image: `docker:cli`
- Uses Docker socket mount: `//var/run/docker.sock:/var/run/docker.sock`
- Runs:
  - `docker compose -f docker-compose.staging.yml down || true`
  - `docker compose -f docker-compose.staging.yml up -d --build`
- Purpose: rebuild and deploy the latest version to the staging environment.

### 3. `e2e_test` (staging smoke check)
- Image: `alpine/curl`
- Waits briefly for startup (`sleep 5`)
- Runs: `curl -f http://host.docker.internal:8080/health`
- Purpose: verify the staged service is reachable and healthy before production deploy.
- Fails the pipeline if the health check does not return success.

### 4. `deploy_production`
- Image: `docker:cli`
- Uses the same Docker socket mount for host Docker control.
- Runs:
  - `docker compose -f docker-compose.production.yml down || true`
  - `docker compose -f docker-compose.production.yml up -d --build`
- Purpose: deploy the tested build to production.

## Environments
### Staging (`docker-compose.staging.yml`)
- Service: `app`
- Container: `more_than_chess_staging`
- Port mapping: `8080:80`
- Environment: `ENVIRONMENT=staging`

### Production (`docker-compose.production.yml`)
- Service: `app`
- Container: `more_than_chess_production`
- Port mapping: `8081:80`
- Environment: `ENVIRONMENT=production`

## Deployment Flow
1. Commit triggers Woodpecker pipeline.
2. Unit tests run in a clean Python container.
3. Staging is rebuilt and restarted via Docker Compose.
4. E2E health check validates staging (`/health` on port 8080).
5. On success, production is rebuilt and restarted via Docker Compose.
