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
docker compose up -d --wait             # Postgres on 127.0.0.1:5432

cd backend
uv sync                                 # Python 3.13 + dependencies
uv run python manage.py migrate
uv run python manage.py runserver       # http://127.0.0.1:8000  (API docs: /api/docs/)
uv run pytest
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

Invitation emails are printed to the runserver console (console email backend).
