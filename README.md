# OpsFlow

Multi-tenant incident management and on-call platform (PagerDuty-like).

| Folder | What | Stack |
|---|---|---|
| `backend/` | REST + WebSocket API | Python 3.13, Django 6.1, DRF, PostgreSQL, Redis, Celery, Channels |
| `frontend/` | Web app ([frontend/README.md](frontend/README.md)) | Next.js 16, React 19, TypeScript, Tailwind |

Roadmap: [PLAN.md](PLAN.md) · Progress and decisions: [PROGRESS.md](PROGRESS.md) ·
Deploying: [docs/deploy-aws.md](docs/deploy-aws.md)

## Local development

Prerequisites: Docker, [uv](https://docs.astral.sh/uv/), Node.js 24+.

Quick start:

```bash
make setup   # once: creates .env files from the templates, installs Python and Node packages
make dev     # Postgres + Redis, migrations, then Django, Celery worker + beat and Next.js
             # in one terminal: http://localhost:3000. Ctrl-C stops them all
make         # lists every command (test, lint, e2e, schema, stack, …)
```

The steps `make dev` runs, by hand:

```bash
cp .env.example .env                    # infrastructure (Postgres)
cp backend/.env.example backend/.env    # Django settings; values must match .env
docker compose up -d --wait             # Postgres :5432 and Redis :6379 (localhost only)

cd backend
uv sync                                 # Python 3.13 + dependencies
uv run python manage.py migrate
uv run python manage.py runserver       # http://127.0.0.1:8000, HTTP + WebSockets (API docs: /api/docs/)
uv run pytest -n auto                   # ~15 s on all cores; tasks run inline, two tests use the real Redis
uv run pytest --cov                     # + coverage report (fails under 95%)
```

Background work (emails, escalations, nightly cleanup) runs in Celery. In two
more terminals, from `backend/`:

```bash
uv run celery -A config worker -l info  # runs tasks
uv run celery -A config beat -l info    # queues periodic tasks (run exactly one)
```

Without a worker the API still works, but nothing is emailed and nobody is paged.

The web app, in one more terminal:

```bash
cd frontend
npm install
npm run dev                             # http://localhost:3000: register, create an org, report an incident
npm test                                # unit tests
npx playwright install chromium         # once
npm run e2e                             # browser tests against the running Django + Next.js
```

### Trying the API

Swagger UI at http://127.0.0.1:8000/api/docs/ lists every endpoint. From a shell:

```bash
API=http://127.0.0.1:8000/api/v1
curl -s -X POST $API/auth/register/ -H 'Content-Type: application/json' \
  -d '{"email": "you@example.com", "password": "a-long-passphrase"}'
ACCESS=$(curl -s -X POST $API/auth/token/ -H 'Content-Type: application/json' \
  -d '{"email": "you@example.com", "password": "a-long-passphrase"}' | jq -r .access)
curl -s -X POST $API/orgs/ -H "Authorization: Bearer $ACCESS" \
  -H 'Content-Type: application/json' -d '{"name": "Acme"}'
curl -s $API/orgs/acme/services/ -H "Authorization: Bearer $ACCESS"

# An incident: create a service, report #1 on it, acknowledge it, read its timeline
SERVICE=$(curl -s -X POST $API/orgs/acme/services/ -H "Authorization: Bearer $ACCESS" \
  -H 'Content-Type: application/json' -d '{"name": "Payments API"}' | jq -r .id)
curl -s -X POST $API/orgs/acme/incidents/ -H "Authorization: Bearer $ACCESS" \
  -H 'Content-Type: application/json' -d "{\"service\": \"$SERVICE\", \"title\": \"Checkout 500s\", \"severity\": \"sev1\"}"
curl -s -X POST $API/orgs/acme/incidents/1/acknowledge/ -H "Authorization: Bearer $ACCESS"
curl -s $API/orgs/acme/incidents/1/timeline/ -H "Authorization: Bearer $ACCESS"
curl -s "$API/orgs/acme/analytics/summary/?tz=Europe/Berlin" -H "Authorization: Bearer $ACCESS"
```

Emails (invitations, pages) are printed to the **worker's** console (console email backend).

To see an escalation: create a schedule or pick a responder, create an escalation
policy (`POST $API/orgs/acme/escalation-policies/` with
`{"name": "Primary", "rules": [{"delay_minutes": 1, "target_user_id": "<id>"}]}`),
link it to the service (`PATCH .../services/<id>/ {"escalation_policy": "<policy id>"}`),
then create an incident. The page arrives at once; the next level after 1 minute
unless you acknowledge. Your in-app inbox: `GET $API/orgs/acme/notifications/`.

### Live updates (WebSocket)

A browser can't put a JWT on a WebSocket, so it asks for a one-time ticket first:

```bash
curl -s -X POST $API/orgs/acme/ws-ticket/ -H "Authorization: Bearer $ACCESS"
# {"ticket": "...", "expires_at": "...", "path": "/ws/orgs/acme/"}
```

Then connect to `ws://127.0.0.1:8000/ws/orgs/acme/?ticket=<ticket>` within 30
seconds, from an allowed Origin (`WS_ALLOWED_ORIGINS`, default `FRONTEND_URL`).
Every incident change in the org arrives as
`{"type": "incident.event", "incident": {...}, "event": {...}}`. A ticket works
once; get a new one for each reconnect. Close code 4403 means the user lost
access (removed from the org or deactivated).

## The production stack locally

The same images that would run on AWS, with nginx in front, on
http://localhost:8080: the web app at `/`, the API at `/api/`, sockets at `/ws/`.

```bash
# in .env: DJANGO_SECRET_KEY=<python3 -c "import secrets; print(secrets.token_urlsafe(50))">
docker compose --profile app up -d --build --wait   # then browse to http://localhost:8080
curl -s localhost:8080/readyz      # {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}
docker compose logs -f web worker  # JSON lines; one request_id across nginx, web and worker
docker compose --profile app down  # stops everything (db and redis too)
```

`migrate` runs once before `web` starts; `worker`, `beat` and `frontend` start with it.
Production settings apply (`DEBUG=False`, Argon2, secure headers, JSON logs)
except two that need HTTPS or a mail server: the HTTPS redirect is off and
mail is printed to the worker's log.

| Path | What |
|---|---|
| `/readyz` | readiness of Django: database and Redis reachable, else 503 |
| `/healthz` | liveness of the Next.js server (Django's own `/healthz` is for container probes) |

Every response has an `X-Request-ID`; quote it in bug reports, it finds the
log lines. Errors go to Sentry when `SENTRY_DSN` is set.

## CI

[.github/workflows/ci.yml](.github/workflows/ci.yml) runs on every push to
`main` and every pull request:
- ruff (lint and format)
- migrations and OpenAPI schema checks
- the test suite on Postgres 18 and Redis 8, with coverage of at least 95%
- `check --deploy` with production settings
- a build of the production image (not pushed)
- frontend: ESLint, typecheck, unit tests, production build, and a check that
  the TypeScript API types match Django's schema
- end to end: Playwright drives Chromium against Django (Postgres + Redis)
  and the production build of the web app
- a build of the frontend image, checked to run as non-root and answer `/healthz`
