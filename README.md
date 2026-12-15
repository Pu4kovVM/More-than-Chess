# More than Chess

A minimal Python web service that serves a welcome message and a health-check endpoint. The project includes Dockerized deployment configs for staging and production and a Woodpecker CI pipeline.

## Tech Stack

- **Language:** Python 3.11
- **Runtime:** Standard library (`http.server`)
- **Containerization:** Docker
- **Orchestration:** Docker Compose
- **CI/CD:** Woodpecker CI

## Endpoints

- `GET /` — Returns `Welcome to More than Chess!`
- `GET /health` — Returns `More than Chess is healthy and running!` (HTTP 200)

## Run Locally (Python)

Requires Python 3.11+.

```bash
python app.py
```

The server listens on `http://localhost:80`.

## Run with Docker

```bash
docker build -t more-than-chess .
docker run --rm -p 8080:80 more-than-chess
```

Then open `http://localhost:8080` (or `http://localhost:8080/health`).

## Run with Docker Compose

### Staging

```bash
docker compose -f docker-compose.staging.yml up -d --build
```

- App: `http://localhost:8080`
- Container: `more_than_chess_staging`

### Production

```bash
docker compose -f docker-compose.production.yml up -d --build
```

- App: `http://localhost:8081`
- Container: `more_than_chess_production`

## Tests

Run the unit test:

```bash
python test_unit.py
```

## CI/CD

The Woodpecker pipeline (`.woodpecker.yml`) runs:
1. Unit tests
2. Deploy to staging
3. E2E health check against staging (`/health`)
4. Deploy to production (manual promotion)
