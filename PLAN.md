# OpsFlow — Build Plan

The full roadmap. `PROGRESS.md` tracks where we are in it; this file says where
we are going and why. Each step ends with a **Definition of Done (DoD)**: code,
tests and a commit. A step is never "done" without its tests.

---

## 1. Scope

A multi-tenant incident management and on-call API (PagerDuty-like), consumed
later by a separate Next.js frontend.

**In scope:** accounts, organizations, invitations, RBAC, services, incidents,
comments and timeline, on-call schedules, escalation policies, notifications
(email + in-app + WebSocket), reliability analytics.

**Out of scope (stretch, only after Phase 8):** teams within an org, inbound
alert webhooks with dedup keys, SMS/phone/Slack notifications, SSO, billing.

---

## 2. Architecture decisions (summary — details in PROGRESS.md ADR log)

| Topic | Decision |
|---|---|
| Repo | Monorepo: `backend/` (Django) and `frontend/` (Next.js, from F0). Compose at the root runs the shared infrastructure |
| Layout | `backend/config/` = project package; feature apps in `backend/apps/<name>/` |
| Settings | One `settings.py`, all environment-specific values from env vars (`django-environ`) |
| Database | PostgreSQL 18. Shared database, shared schema; every tenant-owned table has an `organization` FK |
| Primary keys | UUID (`uuid4`) on all domain models, so IDs in URLs can't be enumerated. Trade-off: bigger indexes than integers, fine at this scale |
| Tenancy in the API | The org is in the URL: `/api/v1/orgs/{org_slug}/incidents/`. The org is **never** taken from the request body |
| Cross-tenant access | Returns **404, never 403**, so the API doesn't reveal that another org's resource exists |
| Business logic | Plain functions in `apps/<app>/services.py` (e.g. `acknowledge_incident(...)`). Views and serializers stay thin; model `save()` stays dumb |
| Auth | JWT access + refresh tokens (`djangorestframework-simplejwt`), short-lived access token, refresh rotation + blacklist |
| Async work | Celery + Redis; every task is idempotent and safe to retry |
| Real-time | Django Channels, Redis channel layer, one WebSocket group per org |
| API docs | OpenAPI via `drf-spectacular` → generate TypeScript types for Next.js |
| Tests | `pytest` + `pytest-django` + `factory_boy`, from Phase 2 onwards |

### Per-app file layout (convention, not a framework)
```
backend/apps/incidents/
├── models.py        # schema + constraints, no business workflows
├── services.py      # write operations / workflows (transactions live here)
├── selectors.py     # only if read queries get complex (don't create it early)
├── serializers.py   # validation + representation
├── views.py         # HTTP glue: auth, permissions, call service, serialize
├── permissions.py
├── urls.py
├── admin.py
├── tasks.py         # Celery tasks (Phase 6)
└── tests/
```

---

## 3. Domain model

```
User ──< Membership >── Organization
            (role)          │
                            ├──< Invitation
                            ├──< Service ──> EscalationPolicy ──< EscalationRule ──> User | Schedule
                            ├──< Schedule ──< RotationMember (user, position)
                            │            └──< ScheduleOverride (user, start, end)
                            ├──< Incident ──< IncidentEvent   (timeline / audit log)
                            │            └──< Comment
                            └──< Notification (recipient, incident, channel, status)
```

| Model | Key fields | Constraints |
|---|---|---|
| **User** | email (login), first_name, last_name, is_active (from `AbstractUser`) | unique email (case-insensitive: `UNIQUE (LOWER(email))`) |
| **Organization** | name, slug, `incident_counter` | unique slug |
| **Membership** | user, org, role ∈ {owner, admin, responder, viewer} | unique (user, org) |
| **Invitation** | org, email, role, `token_hash`, invited_by, expires_at, accepted_at | one *pending* invite per (org, email): partial unique constraint |
| **Service** | org, name, slug, description, is_active, escalation_policy? | unique (org, slug) |
| **Incident** | org, service, `number` (per-org #1, #2…), title, description, severity, status, assignee?, created_by, triggered_at, acknowledged_at, resolved_at, `escalation_step`, `next_escalation_at` | unique (org, number); indexes on (org, status), (org, triggered_at) |
| **IncidentEvent** | incident, actor? (null = system), kind, data (JSON), created_at | append-only |
| **Comment** | incident, author, body (editing: later, if needed) | body not empty |
| **Schedule** | org, name, timezone, rotation_start (local date), handoff_time (local), shift_days | shift_days 1–365 |
| **RotationMember** | schedule, user, position | unique (schedule, position) |
| **ScheduleOverride** | schedule, user, start, end | check end > start |
| **EscalationPolicy** | org, name, repeat_count | — |
| **EscalationRule** | policy, level, delay_minutes, target_user? / target_schedule? | unique (policy, level); check: **exactly one** target |
| **Notification** | org, recipient, incident, channel, status, `idempotency_key`, message, sent_at, read_at | unique idempotency_key; sent_at iff sent |

### Incident state machine
```
triggered ──ack──> acknowledged ──resolve──> resolved
    └───────────────resolve──────────────────────┘
```
Illegal transitions raise a domain error, which becomes HTTP 409. Every transition
writes an `IncidentEvent` in the **same transaction**.

### RBAC matrix
| Action | owner | admin | responder | viewer |
|---|:-:|:-:|:-:|:-:|
| Read org data | ✅ | ✅ | ✅ | ✅ |
| Create / ack / resolve / comment on incidents | ✅ | ✅ | ✅ | ❌ |
| Manage services, schedules, escalation policies | ✅ | ✅ | ❌ | ❌ |
| Invite / remove members, change roles | ✅ | ✅* | ❌ | ❌ |
| Delete org, transfer ownership | ✅ | ❌ | ❌ | ❌ |

\* admins can't promote anyone to owner, and can't remove an owner.

---

## 4. API surface (v1)

```
POST   /api/v1/auth/register/            POST /api/v1/auth/token/
POST   /api/v1/auth/token/refresh/       POST /api/v1/auth/logout/
GET    /api/v1/me/

GET|POST        /api/v1/orgs/
GET|PATCH|DEL   /api/v1/orgs/{org}/
GET             /api/v1/orgs/{org}/members/          PATCH|DEL .../members/{id}/
GET|POST        /api/v1/orgs/{org}/invitations/      DEL .../invitations/{id}/
POST            /api/v1/invitations/accept/          (token in body)

CRUD            /api/v1/orgs/{org}/services/
CRUD            /api/v1/orgs/{org}/escalation-policies/
CRUD            /api/v1/orgs/{org}/schedules/        GET .../schedules/{id}/on-call/?at=
GET|POST|DEL    .../schedules/{id}/overrides/[{id}/]
GET|POST        /api/v1/orgs/{org}/incidents/        ?status=&severity=&service=&assignee=
GET|PATCH       /api/v1/orgs/{org}/incidents/{number}/   (per-org number, ADR 035)
POST            .../incidents/{number}/acknowledge/ | resolve/ | assign/
GET|POST        .../incidents/{number}/comments/
GET             .../incidents/{number}/timeline/
GET             /api/v1/orgs/{org}/notifications/    POST .../{id}/read/  POST .../read-all/
GET             /api/v1/orgs/{org}/analytics/summary/?since=&until=&tz=
POST            /api/v1/orgs/{org}/ws-ticket/        → single-use ticket (30 s)
WS              /ws/orgs/{org}/?ticket=
```
Errors use one envelope everywhere:
`{"error": {"code": "...", "message": "...", "details": {...}}}`

---

## 5. Phases and steps

### Phase 1 — Python fundamentals ✅ (shortened, ADR 005)
Lesson 1 done. Further Python is taught when it first appears in Django code.

### Phase 2 — Project architecture, models, ORM, migrations, admin
| Step | Build | Concepts | DoD |
|---|---|---|---|
| 2.1 | Deps, `startproject config .`, Postgres in Compose, env-based settings | project vs app, settings module, WSGI/ASGI, 12-factor | `manage.py check --database default` passes; no secrets in git; **no migrate** |
| 2.2 | `apps/accounts`: custom `User` (email login) + `UserManager`, first `migrate`, pytest-django + factory_boy setup | `AbstractBaseUser` vs `AbstractUser`, managers, `AUTH_USER_MODEL`, migrations | tests: create user, create superuser, email normalised, password hashed |
| 2.3 | `apps/organizations`: Organization, Membership | ForeignKey, `on_delete`, `related_name`, `UniqueConstraint`, `TextChoices` | tests: duplicate membership rejected at DB level |
| 2.4 | `apps/services`, `apps/incidents`: Service, Incident (models only) | indexes, `CheckConstraint`, nullable FKs, `auto_now_add`, UUID PKs | migrations reviewed (`sqlmigrate`); constraint tests |
| 2.5 | Django Admin for all models | `ModelAdmin`, `list_display`, `list_select_related`, inlines, search | admin usable; no N+1 on list pages |
| 2.6 | ORM practice | QuerySets are lazy, `filter`/`exclude`/`Q`/`F`, `annotate`/`aggregate`, `select_related` vs `prefetch_related` | short ORM exercises written as tests |

### Phase 3 — Django REST Framework
| Step | Build | Concepts | DoD |
|---|---|---|---|
| 3.1 | Services API with `APIView` (session auth + membership check until Phase 4) | request/response cycle, `Serializer` vs `ModelSerializer` | API tests for list/create/retrieve |
| 3.2 | Refactor to `ModelViewSet` + router | generic views, mixins, routers, what a ViewSet hides | same tests stay green |
| 3.3 | Validation | field / object `validate`, DB constraints vs serializer validation | 400 tests for each rule |
| 3.4 | Exception handler, pagination, filtering | custom `EXCEPTION_HANDLER`, cursor pagination, `django-filter` | uniform error envelope tested |
| 3.5 | OpenAPI schema | `drf-spectacular`, `extend_schema` | `/api/schema/` + Swagger UI; schema check in tests |

### Phase 4 — Authentication, multi-tenancy, RBAC
| Step | Build | Concepts | DoD |
|---|---|---|---|
| 4.1 | Register, JWT obtain/refresh/logout, `/me` | simplejwt, token rotation + blacklist, password validators, BFF token storage (§6) | auth tests incl. expired / blacklisted tokens |
| 4.2 | Org create (creator becomes owner) + org-scoped URL routing | nested routes, `transaction.atomic` | creator membership created atomically |
| 4.3 | Tenant scoping: a base ViewSet that resolves `{org}` → membership | `get_queryset`, `initial()`, `request` attributes | **cross-tenant tests: every endpoint returns 404 for another org's data** |
| 4.4 | RBAC permission classes | `BasePermission`, `has_permission` vs `has_object_permission` | permission matrix tested with a parametrised test |
| 4.5 | Invitations | token generation, store hash only, expiry, email console backend | accept / expired / reused / wrong-email tests |
| 4.6 | Retrofit Phase 3 Services API onto auth + tenancy | — | all old tests updated, nothing unauthenticated left |

### Phase 5 — Incident lifecycle and data integrity
| Step | Build | Concepts | DoD |
|---|---|---|---|
| 5.1 | Incident create with per-org number | `select_for_update`, `F()` expressions, race conditions | concurrency test: no duplicate numbers |
| 5.2 | State machine in `services.py`: ack / resolve / assign | service layer, domain exceptions → 409 | transition table tested exhaustively |
| 5.3 | IncidentEvent timeline + comments | append-only audit log, JSONField | every transition writes exactly one event |
| 5.4 | Query optimisation | `select_related`, `prefetch_related`, `Prefetch`, indexes, `EXPLAIN` | `django_assert_max_num_queries` on list endpoints |
| 5.5 | Analytics: MTTA, MTTR, counts by service / severity | `aggregate`, `annotate`, `ExpressionWrapper`, `TruncDay` | numbers verified against fixture data |

### Phase 6 — Redis, Celery, schedules, escalation
| Step | Build | Concepts | DoD |
|---|---|---|---|
| 6.1 | Redis + Celery worker in Compose, first task | broker vs result backend, `delay`, `transaction.on_commit` | task tested eagerly and with a real worker |
| 6.2 | On-call schedules + overrides + `on-call?at=` | timezone-aware maths, `zoneinfo` | DST-boundary tests |
| 6.3 | Escalation policies + rules API | conditional constraints, nested serializers | exactly-one-target constraint tested |
| 6.4 | Escalation engine: on trigger, schedule level 0; each level checks the state, notifies, schedules the next level | countdown/eta, idempotency, retries, `select_for_update` inside tasks | acked incident stops escalating; task re-run is harmless |
| 6.5 | Notifications (email + in-app), idempotency key | `send_mail`, retry with backoff | duplicate task run → one notification |
| 6.6 | Celery beat: expire invitations, nightly cleanup | periodic tasks | beat schedule tested |

### Phase 7 — Real-time with Channels
| Step | Build | Concepts | DoD |
|---|---|---|---|
| 7.1 | ASGI app, Channels, Redis channel layer | ASGI vs WSGI, consumers, groups | — |
| 7.2 | WebSocket auth: short-lived single-use ticket from REST + org membership check on connect | WS middleware | unauthenticated / non-member / reused-ticket connections rejected |
| 7.3 | Broadcast incident events to `org_<id>` after commit | `on_commit` + `async_to_sync(group_send)` | `WebsocketCommunicator` tests |

### Phase 8 — Production readiness ✅ (8.6 written, not run)
| Step | Build | Concepts | DoD |
|---|---|---|---|
| 8.1 | Test hardening: coverage gaps, factories cleanup | coverage, test pyramid | coverage ≥ 90% on `services.py` / permissions |
| 8.2 | Security | `check --deploy`, throttling, CORS, security headers, secret handling | `check --deploy` clean |
| 8.3 | Dockerfile (multi-stage, uv, non-root) + full Compose: web, worker, beat, db, redis, nginx | gunicorn + uvicorn workers, static files | `docker compose up` runs the stack |
| 8.4 | GitHub Actions: ruff, tests on Postgres + Redis services, image build | CI caching with uv | green pipeline on PRs |
| 8.5 | Observability: structured logging, request IDs, health/readiness endpoints, Sentry | — | errors visible in Sentry |
| 8.6 | AWS deploy (ECS Fargate + RDS + ElastiCache, or EC2 to start) | IaC basics, secrets manager | public demo URL |

---

## 6. Frontend track (Next.js + TypeScript + Tailwind)

The frontend starts once there is a stable, typed API to build on. Before that
it would be built against an API that is still changing. Each milestone starts
when its backend phase is done.

| Milestone | Starts after | Build |
|---|---|---|
| F0 | Phase 3.5 (OpenAPI schema) | Next.js App Router scaffold, Tailwind, types generated from `/api/schema/` with `openapi-typescript`, a typed fetch client |
| F1 | Phase 4 | Login / register / accept invite, org switcher, route protection |
| F2 | Phase 5 | Incident list (filters, pagination), incident detail + timeline + comments, ack/resolve/assign actions, services pages, analytics dashboard |
| F3 | Phase 6 | Schedules (who is on call now), escalation policy editor, notification inbox |
| F4 | Phase 7 | Live updates over WebSocket: incident list and timeline update without reloading |
| F5 | Phase 8 | Frontend CI (lint, typecheck, Playwright smoke test), deployment |

**Status (2026-12-23): F0–F5 done** (ADRs F-001 to F-008 in PROGRESS.md). The
BFF plan below was built as written; CORS was never needed, because the
WebSocket has its own Origin allow-list (ADR 048) and needs no CORS.

### Decisions that affect the backend
- **Where the browser keeps tokens (decided in Phase 4.1).** JWTs in `localStorage`
  can be stolen by any XSS. Plan: Next.js acts as a backend-for-frontend (BFF).
  Its server-side route handlers call Django and keep the tokens in `httpOnly`,
  `Secure`, `SameSite=Lax` cookies, so browser JavaScript never sees a JWT. Django
  stays a plain bearer-token API, which other clients (mobile, CLI) can also use.
- **CORS.** With the BFF, the browser talks only to Next.js, which talks to Django
  server-to-server, so CORS is mostly unnecessary. `django-cors-headers` gets added
  only if the browser has to call Django directly (e.g. the WebSocket in F4).
- **Contract.** `drf-spectacular` generates the OpenAPI schema, and the frontend
  types are generated from it. Changing the API means regenerating the types; the
  TypeScript compiler then shows every place in the frontend that broke.
- **WebSocket auth (F4).** The browser can't attach an `Authorization` header to a
  WebSocket, so Phase 7.2 adds a short-lived, single-use WS ticket issued over REST.

---

## 7. Working agreement

- **You write the code.** I explain the concept, set the task and its DoD, then review it like a PR.
- One step = one or more small commits, with clear messages.
- Tests ship with the feature, not after it.
- `PROGRESS.md` is updated at the end of every session.
