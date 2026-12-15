# More Than Chess

A lightweight Python web service (standard library only) that serves simple HTTP responses and a health check endpoint.

## Project description
This project runs a small HTTP server built with Python's `http.server` module. It is intended as a minimal app/container example with CI/CD and Docker Compose workflows.

Current behavior:
- `GET /` returns: `Welcome to More than Chess!`
- `GET /health` returns: `More than Chess is healthy and running!` (plain text)

## Tech stack
- Python 3.11
- Standard library only (`http.server`)
- Docker (see `Dockerfile`)
- Docker Compose (staging/production configs)
- Woodpecker CI (`.woodpecker.yml`) running unit tests and Docker-based deploy steps

## Run instructions

### Prerequisites
- Python 3.11+ (recommended: Python 3.11 to match CI/Docker)
- Optional: Docker + Docker Compose (for containerized runs)

### Run locally (without Docker)
From the repo root:

```bash
python app.py
```

The server listens on port `80` (as defined in `app.py`). On many systems, binding to port 80 requires elevated privileges (run with admin/sudo if needed), or change the port in `app.py` for local development.

Example checks (once running):
- `GET http://localhost/`
- `GET http://localhost/health`

### Run with Docker
Build the image:

```bash
docker build -t more-than-chess .
```

Run the container (maps host port 8080 to container port 80):

```bash
docker run --rm -p 8080:80 more-than-chess
```

Then test:
- `http://localhost:8080/`
- `http://localhost:8080/health`

### Run with Docker Compose

**Staging** (exposes host port `8080`, container `80`):

```bash
docker compose -f docker-compose.staging.yml up -d --build
```

**Production** (exposes host port `8081`, container `80`):

```bash
docker compose -f docker-compose.production.yml up -d --build
```

## Tests
Run the unit test script:

```bash
python test_unit.py
```

## Notes
- `test_unit.py` currently contains a placeholder test.
- CI pipeline is defined in `.woodpecker.yml`.
