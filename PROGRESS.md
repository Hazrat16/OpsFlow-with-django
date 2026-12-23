# OpsFlow — Progress Log

Running record of phases, architectural decisions, and pending work.
The full roadmap (domain model, API, step-by-step plan) is in [PLAN.md](PLAN.md).
Updated at the end of every session.

## Phase status

| Phase | Topic | Status |
|-------|-------|--------|
| 1 | Python + Django fundamentals | ⏭️ Python track cut short after Lesson 1 (ADR 005) |
| 2 | Project architecture, models, ORM, migrations, admin | ✅ Done (Step 2.6 ORM exercises still open for the user) |
| 3 | DRF: serializers, views, viewsets, routers, validation, errors | ✅ Done (2026-12-21) |
| 4 | JWT, custom user, org isolation, RBAC | ✅ Done (2026-12-21) |
| 5 | Incident lifecycle, transactions, audit log, query optimization | ✅ Done (2026-12-21) |
| 6 | Redis, Celery, background jobs, escalation | ✅ Done (2026-12-21) |
| 7 | Channels + WebSockets | ✅ Done (2026-12-21) |
| 8 | Testing, security, Docker, CI/CD, monitoring, AWS | ✅ Done (2026-12-21). 8.4 not pushed; 8.6 is a guide, not run (needs your AWS account) |
| F0–F5 | Frontend: scaffold + typed client, auth, incidents/services/analytics, schedules/policies/inbox, live updates, CI + image | ✅ Done (2026-12-23). CI not run on GitHub yet; AWS part is in the guide, not deployed |

## Architectural decisions (ADR log)

| # | Date | Decision | Reason |
|---|------|----------|--------|
| 001 | 2026-12-16 | Use **uv** for the Python version (3.13), venv, deps and lockfile | System Python is 3.10 and has no `ensurepip`. Django 6.x needs 3.12+. A lockfile gives reproducible Docker/CI builds. |
| 002 | 2026-12-16 | Keep the repo on the NTFS drive. Put the venv at `~/.venvs/opsflow` (`UV_PROJECT_ENVIRONMENT`), set `UV_LINK_MODE=copy` and `core.fileMode=false` | NTFS (fuseblk) breaks venv symlinks and exec bits, and uv's hardlinks can't cross filesystems |
| 003 | 2026-12-16 | Condensed Python track (3 lessons + mini-capstone) before Django | Experienced engineer. Focus on idioms Django depends on. |
| 004 | 2026-12-16 | `.venv` in the repo is a **symlink** to `~/.venvs/opsflow`. `link-mode = "copy"` lives in `pyproject.toml` | Env vars only exist in interactive shells. Without them uv silently built a second venv on NTFS. Now uv, VS Code and any subprocess all find the same venv with no env vars. |
| 005 | 2026-12-17 | Stop the standalone Python track after Lesson 1. Teach Python features (classes, dunders, decorators, context managers) just in time, inside Django code | User's choice: learn by building. Lesson 2 files kept in `learning/lesson02` as optional reference |
| 006 | 2026-12-17 | Django 6.1.x, DRF 3.18.x, Postgres 18 in Docker Compose (Django runs on the host for now), `django-environ` for settings | Current stable releases. Single `settings.py` driven by env vars (12-factor), no base/dev/prod split until there is a real need |
| 007 | 2026-12-17 | Layout: `config/` = project package, feature apps under `apps/` | Keeps 8+ apps out of the repo root. `config` makes clear it is wiring, not features |
| 008 | 2026-12-17 | Custom `User` model created **before the first `migrate`** | Swapping `AUTH_USER_MODEL` after the first migration is a painful manual data migration. Django docs recommend it for every new project |
| 009 | 2026-12-18 | **Monorepo:** Django in `backend/`, Next.js in `frontend/` (from F0). Root keeps Compose, docs, `.gitignore`, `.vscode`. Env split: root `.env` = Compose/infrastructure (`POSTGRES_*`), `backend/.env` = Django | One portfolio link, one Compose file for the whole stack, API + UI changes in one PR. Each service owns its own config, as it will in containers |
| 010 | 2026-12-18 | `User(AbstractUser)` with `username = None`, UUID PK, email login. Emails stored as typed (domain lowercased), unique via `UNIQUE (LOWER(email))`, looked up with `User.objects.with_email()` (`LOWER(email) = LOWER(%s)`) | `AbstractUser` keeps the admin/permissions integration for free. Lowercasing the local part changes user data, so case is ignored in comparisons instead. `email__iexact` generates `UPPER(...)`, which can't use the `LOWER` index (checked with EXPLAIN: seq scan vs index scan) |
| 011 | 2026-12-19 | `apps.core.models.BaseModel` (abstract): UUID PK + `created_at` + `updated_at` for every domain model (not User) | Same three columns on ~12 models. An abstract model copies field definitions into each table: no shared table, no JOIN |
| 012 | 2026-12-19 | Enforce enums and invariants in Postgres too: `CheckConstraint` for `role IN (...)` and lowercase slug, `UniqueConstraint` with `violation_error_message` | `choices` is only checked by forms/serializers; `bulk_update`, raw SQL or a bug would bypass it. The message makes `full_clean()`/serializers report a clean 400 instead of a 500 |
| 013 | 2026-12-19 | Admin pages must cost a constant number of queries; every list/inline has a "1 row vs 10 rows" query-count test. Member inline is read-only for `user`; members are added from the Membership admin | Measured: editable autocomplete inline = 2 queries per member. Customers will manage members through the API (Phase 4); the admin is for staff |
| 014 | 2026-12-19 | `on_delete` per relation: Service→Org `CASCADE`; Incident→Service **`RESTRICT`**; Incident→User (`created_by`, `assignee`) `SET_NULL` | You can't delete a service with incidents (retire it with `is_active=False`). `PROTECT` would also block deleting a whole org, because the cascade reaches services before incidents; `RESTRICT` allows it when the referencing incidents are deleted in the same operation. Deleting a user must never delete incident history |
| 015 | 2026-12-19 | `Incident.organization` is stored even though `service.organization` implies it. The match is checked in `clean()` (and in the Phase 5 service layer); the factory derives the org from the service | Every incident query is tenant-scoped and needs the org in its indexes. Django has no composite foreign keys, so the database can't enforce this cross-table rule |
| 016 | 2026-12-19 | Lifecycle consistency in `CHECK` constraints: `resolved_at` set ⇔ resolved; `acknowledged_at` set when acknowledged, null when triggered; timestamps never before `triggered_at`; `number ≥ 1` | Phase 5 transitions get a safety net: no bug can store an impossible state, and it's what MTTA/MTTR analytics will depend on |
| 017 | 2026-12-19 | Indexes come from the query patterns: `(org, status, triggered_at DESC)` for the list, `(org, triggered_at DESC)` for unfiltered lists and time ranges. Each has an `EXPLAIN` test on realistic data after `ANALYZE` | The planner chooses by statistics; a 1-row test table gave a misleading plan. Tests assert which index serves the filter, not the exact plan shape |
| 018 | 2026-12-20 | DRF secure by default: `IsAuthenticated` globally, session auth until JWT (4.1), JSON-only parser, tests send JSON | DRF's default is `AllowAny`. With form data, a missing boolean silently becomes False (it's treated as an unchecked checkbox): this hit `is_active` in a test |
| 019 | 2026-12-20 | Org comes from the URL only (`get_org_for_member` → 404 for non-members), objects are looked up by `(org, pk)`, and the serializer gets the org through `context` | Body fields like `organization` are ignored, so a client can't write into another tenant. A known foreign UUID is still a 404 |
| 020 | 2026-12-20 | Serializers re-check DB constraints that users can trip (e.g. unique `(org, slug)`), and expected DB errors map to explicit status codes (`RestrictedError` → 409) | DRF never calls `full_clean()`, so model constraints surface as IntegrityError → 500 unless the serializer checks them first. The DB constraint still catches races |
| 021 | 2026-12-20 | ViewSets + `SimpleRouter(use_regex_path=False)` for resource APIs; the tenant scope lives in `get_queryset()`, the org is a `cached_property` on the view; domain conflicts raise `apps.core.exceptions.Conflict` (409) | `get_queryset` is the single place both list and `get_object` read from, so cross-tenant 404s can't be forgotten per action. Path converters (`uuid`) kept from 3.1. No PUT (`http_method_names`). SimpleRouter, not DefaultRouter: no API-root page |
| 022 | 2026-12-21 | Validation layers: field rules in serializer fields / `validate_<field>`; rules needing several fields or DB state in `validate()`; DB constraints stay as the last line, and a `UniqueConstraint` IntegrityError (matched by **constraint name** via psycopg `diag`) becomes the same 400. Service slug is derived from the name when omitted and never changes on rename; a service with open incidents can't be deactivated | Serializer checks give good 400s; only the DB is race-proof. Matching the constraint name is exact, unlike parsing the message. The `atomic()` savepoint keeps the outer transaction usable |
| 023 | 2026-12-21 | One error envelope `{"error": {code, message, details}}` from a custom `EXCEPTION_HANDLER`. `code` is DRF's error code (stable, for clients); validation details are field → [messages]. Django's `Http404`/`PermissionDenied` are replaced by generic ones (no model names). Non-API exceptions are left to Django (logged, bare 500) | The frontend switches on `code`, not on wording. Swallowing unknown exceptions into a JSON 500 would hide them from logging |
| 024 | 2026-12-21 | Cursor pagination by default (`{next, previous, results}`, page_size 50, max 100); filters are django-filter + SearchFilter + our `OrderingFilter` (always appends `id`); views list `ordering_fields` explicitly; booleans use `StrictBooleanFilter` (400 on unknown values) | Offsets shift as incidents arrive; cursors don't, and need no COUNT. Ties need a unique last sort key or pages repeat/skip rows. django-filter's BooleanFilter silently ignores typos |
| 025 | 2026-12-21 | OpenAPI 3 via drf-spectacular at `/api/schema/` + Swagger UI at `/api/docs/`, public (`AllowAny`); `COMPONENT_SPLIT_REQUEST`; error responses documented with `extend_schema_view`; a test runs `spectacular --validate --fail-on-warn` | The schema describes endpoints, not data, and the frontend generates TS types from it (F0). Split components make read-only fields absent from request types. Fail-on-warn keeps "unknown type" out of the contract |
| 026 | 2026-12-21 | JWT (simplejwt): access 15 min, refresh 7 days, **rotation + blacklist** (a refresh token is single-use), logout blacklists the refresh token. JWT first in the auth classes (anonymous → 401 + `WWW-Authenticate: Bearer`); SessionAuthentication kept for the browsable API / Swagger after admin login. Signing key = SECRET_KEY | Short access tokens limit what a stolen one can do (they can't be revoked); rotation means a stolen refresh token dies the next time either party uses it. Browser storage is the BFF's job (PLAN §6) |
| 027 | 2026-12-21 | `ScopedRateThrottle` only on `throttle_scope = "auth"` views (register, token, refresh, logout, invitation accept), 20/min per client, in the cache. Login errors are identical for unknown email and wrong password | Brute-force and enumeration protection where it matters, without rate-limiting normal API use. Registration still reveals "email taken" (accepted; throttled) |
| 028 | 2026-12-21 | Tenancy: `OrgScopedMixin` resolves `<org_slug>` + user → `Membership` (1 query, cached) and scopes `get_queryset()`. Non-member → 404, role too low → 403, anonymous → 401 (permission order: IsAuthenticated, then HasOrgRole) | One place for the tenant boundary; every org endpoint gets it by inheritance. A member already knows the org exists, so 403 leaks nothing |
| 029 | 2026-12-21 | RBAC = role hierarchy (`ROLE_RANK`: viewer < responder < admin < owner); views declare `read_role` / `write_role` / `method_roles`. Rules that depend on the *target* (admins can't touch owners, last owner) live in `organizations/services.py`, which raises DRF exceptions for now | The §3 matrix is a hierarchy, so a rank comparison expresses it. Object rules need data the permission class doesn't have. Domain errors decoupled from DRF can come in Phase 5 if a non-HTTP caller needs them |
| 030 | 2026-12-21 | "An org always has an owner": changing/removing an owner locks the org's owner rows (`select_for_update`) and checks the locked set | Without the lock, two owners demoting each other concurrently both see 2 owners. Tested with two real threads; the test fails 5/5 without the lock |
| 031 | 2026-12-21 | Invitations: 256-bit `secrets.token_urlsafe`, only its SHA-256 stored; one pending invite per (org, email) as a partial unique index; email sent via `transaction.on_commit`; token in the link's `#fragment`; accept locks the invitation row (`of=("self",)`), checks used (409) / expired (410) / email match (403, address not revealed) / already member (409). Owners can't be invited | A DB leak can't be turned into memberships; random tokens need no slow hash; fragments never reach server logs; on_commit means no email for a rolled-back invite |
| 032 | 2026-12-21 | Per-org incident numbers from `Organization.incident_counter`, incremented with `UPDATE ... SET incident_counter = incident_counter + 1` (an `F()` expression) inside the create transaction, then read back. Refuses to run outside `atomic()`. Migration backfills counters from existing incidents | The UPDATE takes the org row lock, so concurrent creates queue instead of reading the same `MAX(number)`. Same transaction as the INSERT: a failed create doesn't burn a number. 8-thread test |
| 033 | 2026-12-21 | Incident state machine as data (`TRANSITIONS` in `incidents/services.py`); illegal transition → `Conflict` code `invalid_transition` (409). Every change locks the incident row (`select_for_update(of=("self",))`) and decides on the locked copy. Status/timestamps are never request input. No DELETE for incidents; no reopen (yet) | The caller's copy can be stale; the lock makes "ack" exactly-once under concurrency (2-thread test). A table is easy to test exhaustively (3 states × 2 actions) |
| 034 | 2026-12-21 | Timeline: `IncidentEvent` (kind + JSON `data`), written by the service in the **same transaction** as the change; no-ops write nothing. Append-only in Python (`save()` refuses updates) **and** in Postgres (BEFORE UPDATE trigger; only `actor → NULL`, i.e. a user delete, is allowed). `data` stores user **ids**, not emails. Comments are their own table (mutable text) plus a `commented` event | An editable audit log isn't one; the trigger covers `queryset.update()` and raw SQL. ids keep PII out of an immutable log |
| 035 | 2026-12-21 | Incidents are addressed by per-org **number** in URLs (`/incidents/42/`); children (`comments/`, `timeline/`) are scoped through the incident (`OrgScopedMixin.organization_field = "incident__organization"` + lookup by org and number). Input and output serializers are separate; views call services | Numbers are what people paste in chat. The child lookup must include the org, or a member could write into another org's incident (test added after a mutation slipped through) |
| 036 | 2026-12-21 | Assignee must be a responder+ member of the incident's org (service layer); the error is the same for "not a member" and "no such user". `?assignee=me|none|<id>`; repeatable `?status=`; bad filter values → 400 | Viewers can't act on incidents, so assigning one is a bug. Same message avoids account probing |
| 037 | 2026-12-21 | Analytics `GET /orgs/{org}/analytics/summary/?since=&until=&tz=`: counts by status/severity/service, MTTA/MTTR (`Avg` of `ExpressionWrapper(end − triggered_at)`, NULLs skipped), daily counts (`TruncDate` in the caller's tz, gaps filled). 3 queries; range ≤ 366 days, default 30 | Computed in SQL regardless of row count. Day buckets depend on the viewer's timezone. MTTA counts only acknowledged incidents |
| 038 | 2026-12-21 | Validation `details` are always field → list: the exception handler wraps service-layer `ValidationError({"field": "msg"})` strings | One shape for the frontend, whether the error came from a serializer or a service |
| 039 | 2026-12-21 | Celery with Redis as **broker only** (no result backend, `task_ignore_result`); `acks_late` + `reject_on_worker_lost` + prefetch 1, so **every task must be idempotent**; Redis `visibility_timeout` 25 h > the longest escalation countdown (24 h cap); time limits 4/5 min. Tasks are queued with `transaction.on_commit` and get ids, never model instances. Tests run eagerly; one test uses a real worker thread on real Redis (own queue) | Nobody awaits a return value. acks_late trades "maybe twice" for "never lost", which idempotency makes safe. A countdown longer than the visibility timeout is redelivered (duplicate). on_commit: the worker must see the row |
| 040 | 2026-12-21 | Schedules in **local wall-clock time** (`rotation_start` local date, `handoff_time`, `shift_days`, IANA `timezone`); shift index from local calendar days; bounds returned in UTC. Overrides win, newest first. People who left the org are skipped (rows kept). Rotation = ordered id list, replaced whole | A handoff stays at 09:00 local across DST (23/25 h shifts). Python subtracts same-tzinfo datetimes as wall clocks (a 23 h shift "is" 24 h), and gap times compare unequal across zones: converting to UTC fixes both |
| 041 | 2026-12-21 | Escalation policy = ordered rules (level = position), each **exactly one** target (user XOR schedule, a CHECK constraint), delay 1–1440 min, `repeat_count` 0–9; written as one nested document (rules replaced in a transaction). `Service.escalation_policy` and `EscalationRule.target_schedule` are **RESTRICT** | Two nullable FKs + CHECK keeps real foreign keys. RESTRICT, not PROTECT: in use → 409, but deleting the org still cascades (PROTECT broke org deletion; found by an engine test) |
| 042 | 2026-12-21 | Escalation engine: one task per step, `escalate(incident_id, step)`; under a row lock it stops unless the incident is still triggered **and** `escalation_step == step`, then notifies, advances the step, sets `next_escalation_at`, writes an `escalated` event (actor null) and queues the next step with a countdown after commit. Ack/resolve clear `next_escalation_at`. A beat sweep every minute re-queues steps overdue by > 2 min | Check-then-act under a lock makes duplicates harmless (redelivery, sweep, races: 2-thread test). The sweep covers lost countdown tasks; the step check makes "lost or just late" not matter |
| 043 | 2026-12-21 | Notifications: one row per (reason, user, channel) with a **unique idempotency key**; in-app rows are "sent" on insert; email rows are sent by a task that locks the row and sends only if pending; retries with backoff 30 s → 8 min, 5 retries, then `failed`. Inbox API per user per org (`?unread=`, `read`, `read-all`) | get_or_create on a unique key is idempotent and race-safe. Email can't be exactly-once (crash after SMTP accepted); the lock + status check keeps the window tiny |
| 044 | 2026-12-21 | Beat (static `CELERY_BEAT_SCHEDULE`, run exactly one beat): overdue-escalation sweep (60 s); nightly: delete expired invitations, purge notifications > 90 days, flush expired JWTs | No DB-backed scheduler needed yet. Test checks every entry names a registered task |
| 045 | 2026-12-21 | `organizations.services.require_responders(org, ids)`: one rule ("responder+ member of this org", same message for unknown accounts) for assignees, rotations, overrides and escalation targets | One place for "who may be put on duty" |
| 046 | 2026-12-21 | ASGI via Channels: `ProtocolTypeRouter` (HTTP → Django as before; WebSocket → `OriginValidator` → `TicketAuthMiddleware` → `URLRouter` → consumer). `daphne` first in INSTALLED_APPS so `runserver` serves both (dev only). Redis channel layer on DB 1 (Celery uses DB 0); tests use the in-memory layer, plus one test on real Redis | One process type serves HTTP and WS. The layer is what lets a request in one process reach sockets in another |
| 047 | 2026-12-21 | WebSocket auth by **single-use ticket**: `POST /orgs/{org}/ws-ticket/` (viewer+, throttled 30/min) → 256-bit token, SHA-256 stored, 30 s TTL, bound to user + org. Redeemed by one conditional `UPDATE ... WHERE used_at IS NULL AND expires_at > now` (rowcount 1 wins; 10-thread test). On connect the consumer re-checks: ticket org = URL org, user active, still a member. Every failure is the same handshake rejection (403) | Browsers can't send headers on a WS; a JWT in the URL ends up in logs and stays valid 15 min. A logged ticket is already used. The UPDATE is the check and the use at once: no race, no lock |
| 048 | 2026-12-21 | Origin allow-list for sockets (`WS_ALLOWED_ORIGINS`, default FRONTEND_URL), checked before the ticket is redeemed | Defence in depth against cross-site WebSocket hijacking; tickets already stop it since no cookie authenticates a socket |
| 049 | 2026-12-21 | Broadcast: a `post_save` receiver on `IncidentEvent` queues `on_commit(..., robust=True)` → `group_send("org.<id>", {"incident": <REST shape>, "event": <REST shape>})`. Payload rendered with DRF's JSONRenderer (exactly the REST JSON). Signals here, not service calls | Events come from services *and* the engine; the model hook catches all, and incidents don't depend on realtime. After commit: nothing for rolled-back work. robust: a Redis outage is logged, the committed change still returns 200 |
| 050 | 2026-12-21 | Revocation: sockets also join `user.<id>`; deleting a Membership (any path, incl. cascades) or deactivating a user sends `session.revoke` → close code 4403 (only that org's socket, or all for deactivation) | A socket outlives the ticket; without this a removed member keeps receiving incidents |
| 051 | 2026-12-21 | Tests hash passwords with MD5 (autouse fixture), production with **Argon2** (PBKDF2 kept for upgrade-on-login; a test checks both). `pytest -n auto` (xdist). Coverage with branches, `fail_under = 95` | The suite went from 5m17s to ~15 s: password hashing was most of it. Speed matters because a slow suite stops being run |
| 052 | 2026-12-21 | Observability: request id per request (from nginx if it matches `[A-Za-z0-9._-]{1,64}`, else generated) in a ContextVar → every log line, the `X-Request-ID` header, a Sentry tag, and Celery message headers (so worker logs carry it). JSON logs (`LOG_FORMAT=json`), one access line per request: path without query string. `/healthz` (liveness, no deps) and `/readyz` (DB + Redis, 503 naming the failed check, details only in logs), answered by a middleware **before** Host validation, logging and redirects | One id joins nginx, Django and Celery logs for one user action. Query strings carry tickets. Load balancers probe with an IP as Host, which ALLOWED_HOSTS rightly rejects |
| 053 | 2026-12-21 | Security settings follow DEBUG: off → HTTPS redirect, HSTS 30 days, secure cookies, proxy SSL header. Subdomain HSTS and preload are opt-in env flags (their check warnings silenced only while off). **EMAIL_URL is required with DEBUG off** (console mail would write invitation links into logs; Django 6.1's `mail.E001` also flags it). `check --deploy` gets `opsflow.W001`: a per-process cache multiplies throttle limits by the worker count. **No CORS** (no django-cors-headers): the browser talks to the Next.js BFF on its own origin, and the BFF calls the API server-to-server; sockets have their Origin allow-list (ADR 048) | Defaults should be safe without anyone remembering a flag. Preload can't be undone quickly. CORS would only widen who can call the API from a browser |
| 054 | 2026-12-21 | Client IP: DRF `NUM_PROXIES = 0` (always REMOTE_ADDR); which proxies to believe is decided once, by uvicorn's `FORWARDED_ALLOW_IPS` (Compose: `*`, since only nginx reaches web; AWS: the VPC CIDR). nginx **replaces** X-Forwarded-For and X-Request-ID instead of appending | With DRF's default a client could send a new fake X-Forwarded-For per request and never hit the login throttle (shown by a test that fails without the fix) |
| 055 | 2026-12-21 | One image (multi-stage: uv builder → python slim runtime, no uv, uid 10001, code owned by root, collectstatic with hashed names, whitenoise). Commands: gunicorn with uvicorn workers (lifespan off, no Server header), Celery worker, beat (exactly one), migrate (a one-off before web). Compose profile `app`: read-only root fs, `/tmp` tmpfs, all capabilities dropped, nginx-unprivileged on 127.0.0.1:8080. TLS ends at the load balancer | Same artefact locally and on AWS. A compromised process can't rewrite its code. Migrations in web's startup would race between replicas |
| 056 | 2026-12-21 | Sentry (when `SENTRY_DSN` is set): Django + Celery integrations, tagged with request_id and release. sentry-sdk 3's `data_collection` replaces `send_default_pii`: user info, cookies, bodies, query strings, SQL parameters and local variables are off; headers go through its denylist (Authorization masked). Tracing off by default | An error report shouldn't be a copy of user data. Tested through the real ASGI app: Django's test client skips the layer where Sentry reads the URL and headers |
| 057 | 2026-12-21 | CI (GitHub Actions): lint · test (Postgres 18 + Redis 8 services; migrations check, schema validation, tests with coverage, `check --deploy` with production values) · image (build, non-root check, `manage.py check` in the container). Token is read-only; nothing is pushed. Validated locally with actionlint; not run on GitHub yet | Each job fails for one reason. Actions are on major tags; pinning to commit SHAs is the stricter next step |
| 058 | 2026-12-21 | AWS target: ECS Fargate (web, worker, beat, migrate task) + RDS Postgres + ElastiCache (TLS, no cluster mode) + ALB (ACM, idle timeout 3600 s for sockets, `/readyz` health check) + Secrets Manager. Written as [docs/deploy-aws.md](docs/deploy-aws.md), **not deployed** | Same image and env as Compose; no servers to patch. Deploying needs the user's account and money, and makes a public URL |

### Frontend ADRs

| # | Date | Decision | Reason |
|---|------|----------|--------|
| F-001 | 2026-12-23 | **BFF.** Login/register are Server Actions that put the access and refresh JWTs in **httpOnly** cookies (`SameSite=Lax`, `Secure` in production, expiring with the JWT). Server Components read through a server-only data layer (`api()` + `read()`: 401 → /login, 404 → not-found); Server Actions write through `write()`, which turns Django's error envelope into form errors. Role checks in the UI only hide controls; Django authorizes everything | Browser JavaScript never holds a token, so an XSS can't steal one. Django stays a plain bearer-token API. One error shape (ADR 038) maps straight onto form fields |
| F-002 | 2026-12-23 | `cacheComponents` and partial prefetching **off**; every org page renders per request (`cache: "no-store"`) | Every page is per-user, live data behind auth. Caching it would risk showing one user's data to another, for no gain |
| F-003 | 2026-12-23 | Token refresh in `proxy.ts`, before rendering: when the access token has < 30 s left, refresh once; concurrent refreshes with the same refresh token share one call, and the result is kept 30 s. New tokens go to the browser (Set-Cookie) **and** to this render (`request.cookies.set`). Django unreachable → keep the cookies; refresh rejected → delete them | Refresh tokens rotate and the old one is blacklisted, so two parallel refreshes would sign the user out. Dedupe is per process: on AWS the frontend target group uses sticky sessions. A Django outage shouldn't log everyone out |
| F-004 | 2026-12-23 | CSP with a fresh **nonce** per request (`script-src 'self' 'nonce-…' 'strict-dynamic'`, `connect-src` = self + the WebSocket origin, `frame-ancestors 'none'`, `object-src 'none'`); `style-src 'unsafe-inline'` (React style attributes). Plus nosniff, `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, Permissions-Policy, no `X-Powered-By` | Scripts run only if this server put them on the page. Inline styles can't run code |
| F-005 | 2026-12-23 | The Next.js server forwards the **client IP** (last X-Forwarded-For entry, only with `TRUST_PROXY=true`) and a validated `X-Request-ID` on every Django call, including token refresh | All Django calls come from the Next.js server: without this, every user shared one login-throttle bucket (20 failures anywhere locked out everyone). Only the last entry was written by our proxy |
| F-006 | 2026-12-23 | openapi-fetch gets a custom `fetch` (`unwrapRequest`) that hands Next.js a URL + options with the body already read. **E2E runs against the production (standalone) build** in CI | In production builds, Next.js's patched `fetch` rebuilt the `Request` from its body stream and every POST reached Django empty. Dev mode was fine, so the e2e suite (run against `next dev`) didn't see it; found by running it through the container stack |
| F-007 | 2026-12-23 | Live updates: a Server Action gets a WS ticket (ADR 047); the browser connects to `WS_PUBLIC_URL`; each `incident.event` triggers a debounced `router.refresh()` (server re-render, no client cache to patch). Close 4403 → back to /orgs; other closes → reconnect with exponential backoff + jitter, then refresh once to catch up | One source of truth: the server render. Refresh after reconnect covers events missed while offline. Jitter stops every tab reconnecting at once after a deploy |
| F-008 | 2026-12-23 | Deployment: standalone Next.js image (multi-stage, non-root uid 10001, read-only fs, no secrets, config read at run time). One origin behind nginx locally (`/` → Next.js; `/api/` `/ws/` `/static/` `/admin/` `/readyz` → Django); on AWS, host-based ALB rules (`app.` / `api.`). Next.js calls Django **directly** on the internal network. nginx passes `Host: $http_host` | Same image in every environment. Direct calls skip a hop and the NAT. `$host` drops the port, and Next.js then rejected every Server Action (Host ≠ Origin): found by the e2e run through nginx |

## Session log

### Session 13 — 2026-12-23
- User asked for the whole frontend track at once: F0–F5 (ADRs F-001 to F-008)
- New: `frontend/` (Next.js 16, React 19, Tailwind 4, TypeScript), with types generated from Django's schema and a typed client
  - auth: login, register, logout; accepting an invitation; org switcher; route protection; token refresh
  - pages: incidents (filters, pagination, detail with timeline and actions), services, members, analytics (column chart, bar lists, table view), schedules (on call now, overrides), escalation policy editor, inbox
  - live updates over the WebSocket; CSP; client IP forwarding
  - delivery: Dockerfile, Compose service, nginx routing, CI jobs (frontend, e2e, frontend image), AWS guide section
- Tests: 44 unit (Vitest) and 6 browser tests (Playwright), each run three ways: `next dev`, the standalone production build, and the full container stack through nginx. CI checked with actionlint and the e2e job run locally; nothing pushed
- Mutation check: removing `router.refresh()` from the live connection failed the live e2e test
- **Bugs found:**
  - every POST from a production build reached Django with an empty body (F-006)
  - nginx's `$host` broke every Server Action (F-008)
  - all users shared one login throttle bucket (F-005)
  - the proxy cleared the user's cookies when Django was merely unreachable (F-003)
  - `/readyz` was no longer reachable through nginx once `/` went to Next.js
  - backend (an older bug): the two real-worker Celery tests shared one Redis queue, so under `-n auto` they could take each other's tasks (1 failure in 3 runs). Fixed with one queue per xdist process; then 4 green runs in a row
- Smaller findings:
  - Next 16 renamed middleware to `proxy.ts`
  - `PageProps` / `LayoutProps` types need `next typegen`, now part of `npm run typecheck`
  - time-zone lists and the browser's time zone cause hydration mismatches, so the server passes the list and the browser's zone is set after mount
  - `next start` doesn't support standalone output, so `npm start` runs `server.js`
  - Playwright locators must be scoped to `main`, because Next's route announcer is also an alert

### Session 12 — 2026-12-21
- User asked for all of Phase 8 at once: Steps 8.1–8.6 (ADR 051–058). 788 tests in ~15 s (`-n auto`), coverage 98% (fails under 95%); ruff, migrations, schema and `check --deploy` clean
- New: Argon2; request ids, JSON logs, health/readiness, Sentry; Dockerfile + nginx + Compose `app` profile (built and run: API, WebSocket, request ids across nginx/web/worker checked live, smoke data deleted); CI workflow (actionlint clean; every step run locally); AWS guide
- Not done on purpose: nothing pushed to GitHub, nothing deployed to AWS
- Mutation checks, 20 in all (id validation, X-Request-ID, query string in logs, context reset, readyz status, readyz leaking errors, health middleware order, id on publish, id in worker, Sentry query strings / locals / tag, Argon2 first, shared-cache check, HSTS, framing, Server header, NUM_PROXIES, Celery log hijack, EMAIL_URL required): all caught, after fixing 3 tests that first missed (below)
- **Security bugs found:** throttling keyed on a client-written X-Forwarded-For (→ ADR 054); console mail in production writes invitation links into logs (→ EMAIL_URL required); load-balancer probes would be rejected by ALLOWED_HOSTS (→ health middleware first)
- Other findings: sentry-sdk 3 removed `send_default_pii`; Django's test client skips where Sentry reads requests (→ ASGI test); Sentry sends source lines, so a secret literal in a test view shows up regardless of settings; eager Celery keeps custom headers in `request.headers`; Compose interpolates variables for inactive profiles; whitenoise's "no directory" warning in tests; admin query-count tests depended on test order (ContentType cache)

### Session 11 — 2026-12-21
- User asked for all of Phase 7 at once: Steps 7.1–7.3 done (ADR 046–050). 747 tests; ruff, migrations and schema clean
- New: ASGI app (HTTP + WS), `POST /orgs/{org}/ws-ticket/`, `ws/orgs/{org}/` streaming incident events, revocation on membership removal / deactivation. Live smoke test: real Daphne server + Redis + `websockets` client received the event; a reused ticket got 403 (test data deleted afterwards)
- Mutation checks, 11 in all (ticket reuse, expiry, ticket org, membership re-check, inactive user, broadcast before commit, robust=False, revoke scope, revoke signal, Origin check, ticket throttle): all caught
- Found: `database_sync_to_async` closes a connection that's inside a transaction, so consumer tests need `django_db(transaction=True)` (a shared-connection shortcut I tried doesn't work); every event now queues a broadcast, which broke a test that asserted "no on_commit callbacks at all"

### Session 10 — 2026-12-21
- User asked for all of Phase 6 at once: Steps 6.1–6.6 done (ADR 039–045). 704 tests; ruff, migrations and schema clean; Redis added to Compose; worker and beat boot
- New: invitation email via Celery; schedules + overrides + on-call; escalation policies (nested rules) linked to services; escalation engine + overdue sweep; email/in-app notifications + inbox API; nightly cleanup. RBAC matrix: 39 endpoints
- Mutation checks, 16 in all (status check, step check, row lock in step, repeat off-by-one, sweep grace, ack clearing next_escalation_at, notification idempotency, email resend, inbox per recipient, DST bounds in UTC, days counted in UTC, rotation leavers, override org scope, viewers on duty, PROTECT, email before commit): all caught
- Found: **PROTECT on Service.escalation_policy broke org deletion** (→ RESTRICT, as ADR 014; org-delete test extended); Python's same-tzinfo subtraction ignores DST (→ UTC bounds); DRF 3.18 reports nested list errors as `{"rules": {"0": {...}}}`; a field validator raising `{field: ...}` nests it twice (→ `require_responders(field=None)`); in eager mode, a `transaction=True` test runs the whole escalation chain at creation, and Celery's eager retry needs `task_eager_propagates` off

### Session 9 — 2026-12-21
- User asked for all of Phase 5 at once: Steps 5.1–5.5 done (ADR 032–038). 501 tests; ruff, migrations and schema clean
- New: incident create/list/detail/edit, acknowledge/resolve/assign, comments, timeline, analytics summary; RBAC matrix now covers 25 endpoints
- Mutation checks, 12 in all (counter → Max+1, no row lock, no atomic, extra transition, assignee role, event save guard, child queryset filter, child org scope, select_related, analytics tenant filter, error-list normalisation, timeline 405). 11 were caught at once; **the child org scope was missed** (outsiders were already 404, members weren't tested) → test added, now caught
- Found: service-layer `ValidationError`s gave `"msg"` where serializers give `["msg"]` (→ normalised, ADR 038); a role check runs before the 405, so read-only views set `write_role = VIEWER`; EXPLAIN for a 6-row timeline picks bitmap scan + sort (test asserts the index, not the shape)

### Session 1 — 2026-12-16
- Assessed JS/TS → Python/Django skill transfer
- Environment setup plan (uv, Python 3.13, ruff, pytest)
- Lesson 1: data model, mutability, truthiness, functions/args, comprehensions, unpacking, modules
- Exercises: `learning/lesson01/ex_01..03`

### Session 2 — 2026-12-16
- Environment set up: uv, Python 3.13.18, venv at `~/.venvs/opsflow`, ruff + pytest, git repo initialised
- Hardened setup (ADR 004): `.venv` symlink, ruff/pytest config in pyproject, VS Code interpreter set to `${workspaceFolder}/.venv`, Ruff extension installed
- Lesson 1 reviewed: all checks pass, ruff clean. Strengths: O(n) set dedupe, `is not None`, None-sentinel default, generator in `all()`, `Counter`, star-unpacking
- Review findings: `row.get(k) == v` makes `filter(x=None)` match rows missing the key; import inside a function; 2 written questions skipped; commit subject too long
- Lesson 2 delivered: classes, class vs instance attrs, dunders, @property, @classmethod, super(), StrEnum, dataclasses

### Session 3 — 2026-12-17
- User chose to skip the rest of the Python track and start the project (ADR 005)
- Stack versions and layout fixed (ADR 006–008). Phase 2 Step 1 assigned
- Wrote PLAN.md: scope, domain model, RBAC matrix, API surface, all phases split into steps with DoD
- Step 2.1 done: Django 6.1.4, DRF 3.18.3, psycopg 3.3, django-environ 0.14, pytest-django, factory-boy. Postgres 18 healthy in Compose (127.0.0.1:5432). `.env` (gitignored, mode 600) + `.env.example`. Missing SECRET_KEY fails at startup; DEBUG defaults to False. Ruff E501 ignored (formatter owns line length)

### Session 4 — 2026-12-18
- Added the frontend track to PLAN.md §6: milestones F0–F5 tied to backend phases, BFF token storage, OpenAPI → TS types, WS ticket auth
- Moved to a monorepo (ADR 009): `git mv` into `backend/`, `.venv` link moved, env split, README added, VS Code interpreter/pytest paths updated. Checks and lint pass from `backend/`. **All Python commands now run from `backend/`**
- Step 2.2 done: accounts app, custom User/UserManager, admin forms for an email-only user, first `migrate` (all Django apps), UserFactory, 22 tests (models, auth, admin). Found and fixed: `iexact` login lookup couldn't use the `LOWER(email)` index (ADR 010)

### Session 5 — 2026-12-19
- Reviewed user's answers to the Step 2.2 questions (Q1 right; Q2 and Q3 half right: emails aren't stored lowercased; `unique=True` exists for Django's `auth.E003` check; a plain-text password makes `check_password` return False, so login breaks)
- Step 2.3 done (ADR 011–013). Python gotcha hit: a class body isn't an enclosing scope, so nested `Meta` can't see a nested `Role` → `MembershipRole` moved to module level
- Dropped Django's automatic index on `Membership.organization_id` (`db_index=False`): the unique (organization_id, user_id) index starts with that column, so it already serves those lookups
- Checked every N+1 test by breaking the code it guards and watching it fail
- Step 2.4 follow-up questions answered by Claude at user's request

### Session 8 — 2026-12-21
- User asked for all of Phase 4 at once: Steps 4.1–4.6 done (ADR 026–031). 344 tests, schema clean
- Breaking: anonymous API requests are 401 (were 403); services writes need admin (Phase 3 tests now act as admin)
- Every new guarantee was checked by breaking it (9 mutations: row lock, admin-can't-make-owner, tenant filter, permission order, atomic org create, on_commit email, annotate/filter order, invite expiry, invite email match); each was caught by the test named for it
- Found: spectacular needed ENUM_NAME_OVERRIDES for two `role` enums, and a fake-view guard on the org list; simplejwt's dict-shaped error detail needed handling in the envelope (its `messages` aren't passed on)

### Session 7 — 2026-12-21
- User asked to finish Phase 3 in one go: Steps 3.3–3.5 done (ADR 022–025). 166 tests; schema validates with no warnings
- Breaking API change (intended): lists are `{next, previous, results}`, errors are `{"error": {...}}`. Existing tests updated
- Found while testing: django-filter's BooleanFilter ignores `?is_active=maybe` (→ StrictBooleanFilter); the schema showed `boolean` with a string enum (→ `extend_schema_field`); a pagination tie test passed even with the tiebreaker removed, since Postgres returned rows in insertion order (→ unit test on the filter). Every new rule was checked by breaking it and seeing its test fail
- My fixture bug: timestamps made before the factory set `triggered_at` were rejected by the DB's "ack/resolve after trigger" checks, so the constraints work

### Session 6 — 2026-12-20
- User chose to solve the ORM exercises themselves, then asked to start Phase 3 with them still unsolved (kept as pending)
- Step 3.2 done (ADR 021): ~70-line APIView → ~35-line ModelViewSet, all 26 API tests unchanged and green; +2 tests (PUT 405, non-UUID 404), 113 total. Checked that the PUT test fails without `http_method_names`
- Step 3.1 done (ADR 018–020). Changed the plan: no unauthenticated endpoints even before Phase 4 (session auth + membership check)
- Step 2.6 set up: `backend/exercises/` (outside pytest testpaths, so the main suite stays green). Checked against a private reference solution, and checked that naive N+1 versions fail. Corrected a wrong hint of mine: Meta.ordering hasn't affected GROUP BY since Django 3.1
- Step 2.4 done: Service + Incident (ADR 014–017). Found: PROTECT would block org deletion (→ RESTRICT); an index test on a 1-row table gave a misleading plan (→ realistic data + ANALYZE); migrations regenerated in dependency order to get one 0001 per app

## Concepts learned
- **Lesson 1:** mutability/identity (`is` vs `==`), truthiness, None-sentinel defaults, `*args`/`**kwargs`/keyword-only, comprehensions + generators, `sorted(key=)`, star-unpacking, `collections.Counter`

## Pending tasks
- [x] Install uv + Python 3.13, set env vars, `git init`, `uv init`, `uv add --dev ruff pytest` (Session 2)
- [x] Solve `learning/lesson01/ex_01_data_model.py`
- [x] Solve `learning/lesson01/ex_02_functions.py`
- [x] Solve `learning/lesson01/ex_03_comprehensions.py`
- [x] Code review of Lesson 1 solutions
- [ ] (optional) Lesson 1 follow-ups and Lesson 2 exercises: skipped by choice, ADR 005
- [x] **Phase 2 · Step 2.1:** deps, `startproject config .`, Postgres 18 in Compose, env-based settings, `manage.py check` (done by Claude at user's request)
- [x] **Phase 2 · Step 2.2:** `apps/accounts` custom User + manager + admin, `AUTH_USER_MODEL`, first `migrate`, 22 tests (implemented by Claude at user's request)
- [ ] Step 2.2 follow-up (user): write the `with_email` test (questions answered and reviewed ✅, committed ✅)
- [x] **Phase 2 · Step 2.3:** `apps/core` BaseModel, `apps/organizations` Organization + Membership + admin, 23 new tests (45 total)
- [x] **Phase 2 · Step 2.4:** `apps/services` + `apps/incidents` models, admin, 40 new tests (85 total)
- [ ] Step 2.4 follow-up (user): questions + exercise, commit
- [x] Phase 5: `assignee` must be a member of the incident's org (ADR 036)
- [x] **Phase 3 · Step 3.1:** Services API (APIView): list/create/retrieve/patch/delete under `/api/v1/orgs/<slug>/services/`, 26 API tests (111 total)
- [x] **Phase 3 · Step 3.2:** `ModelViewSet` + router, same tests green (113 total)
- [x] **Phase 3 · Step 3.3:** validation: derived slug, open-incident deactivation rule, race backstop
- [x] **Phase 3 · Step 3.4:** error envelope, cursor pagination, filtering / search / ordering
- [x] **Phase 3 · Step 3.5:** OpenAPI schema + Swagger UI, schema check test (166 total)
- [x] **Phase 4 · Steps 4.1–4.6:** auth (JWT), orgs, tenancy mixin, RBAC matrix, invitations, services retrofit (344 total)
- [x] **Phase 5 · Steps 5.1–5.5:** numbering, state machine, timeline + comments, query optimisation, analytics (501 total)
- [x] **Phase 6 · Steps 6.1–6.6:** Celery + Redis, schedules, escalation policies, engine, notifications, beat (704 total)
- [x] **Phase 7 · Steps 7.1–7.3:** ASGI + Channels, WS tickets, live incident events (747 total)
- [x] **Phase 8 · Steps 8.1–8.6:** tests/coverage, security, Docker + Compose, CI, observability, AWS guide (788 total)
- [ ] Push to GitHub and watch the first CI run (user's call; the workflow hasn't run on GitHub yet)
- [ ] Deploy to AWS following docs/deploy-aws.md (needs your account; costs money)
- [x] **Frontend F0–F5:** scaffold, auth, incidents/services/analytics, schedules/policies/inbox, live updates, CI + image (44 unit + 6 e2e)
- [ ] First GitHub run of the frontend, e2e and frontend-image CI jobs (with the push above)
- [x] Phase 2 · Step 2.5: admin for every model, with query-count tests (done alongside 2.2–2.4)
- [ ] **Phase 2 · Step 2.6 (user writes it):** solve `backend/exercises/orm_queries.py` (12 functions, 15 tests: filters, Q/F, aggregation, N+1). Includes the "orgs Alice owns" exercise. Then Claude reviews
- [ ] Phase 2 · Steps 2.2–2.6: see PLAN.md §5
- [x] Frontend repo layout: monorepo (ADR 009)
