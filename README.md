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
