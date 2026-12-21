# OpsFlow

Multi-tenant incident management and on-call platform (PagerDuty-like).

| Folder | What | Stack |
|---|---|---|
| `backend/` | REST + WebSocket API | Python 3.13, Django 6.1, DRF, PostgreSQL, Redis, Celery, Channels |
| `frontend/` | Web app (from milestone F0) | Next.js, TypeScript, Tailwind |

Roadmap: [PLAN.md](PLAN.md) · Progress and decisions: [PROGRESS.md](PROGRESS.md)

## Local development

Prerequisites: Docker, [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env                    # infrastructure (Postgres)
cp backend/.env.example backend/.env    # Django settings; values must match .env
docker compose up -d --wait             # Postgres :5432 and Redis :6379 (localhost only)

cd backend
uv sync                                 # Python 3.13 + dependencies
uv run python manage.py migrate
uv run python manage.py runserver       # http://127.0.0.1:8000, HTTP + WebSockets (API docs: /api/docs/)
uv run pytest                           # tests run tasks inline; one test uses the real Redis
```

Background work (emails, escalations, nightly cleanup) runs in Celery. In two
more terminals, from `backend/`:

```bash
uv run celery -A config worker -l info  # runs tasks
uv run celery -A config beat -l info    # queues periodic tasks (run exactly one)
```

Without a worker the API still works, but nothing is emailed and nobody is paged.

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
