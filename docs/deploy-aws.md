# Deploying OpsFlow to AWS

Step 8.6 (backend) and F5 (frontend). This guide has **not been run**: it needs an AWS account, it costs
money from the first hour, and it puts a public URL on the internet. It
describes the target setup and the order to build it in. Every command is a
template: replace `<…>` before running anything.

Target (ADR 058, F-008): **ECS Fargate** runs the same images as `docker compose
--profile app`, **RDS** runs Postgres, **ElastiCache** runs Redis, an
**Application Load Balancer** terminates TLS, and **Secrets Manager** holds
the secrets. Nginx is not used on AWS; the ALB does its job.

```
                 Internet
                    │ HTTPS :443 (ACM certificate)   HTTP :80 → 301 to HTTPS
          ┌─────────▼──────────┐   app.<domain> → frontend
          │ ALB (public subnets)│   api.<domain> → web (REST, /ws/, admin)
          └─────────┬──────────┘   idle timeout 3600 s (WebSockets)
                    │ HTTP, X-Forwarded-For / -Proto set by the ALB
   ┌────────────────▼─────────────────┐   private subnets, 2 AZs
   │ ECS service "frontend" (2+ tasks)│  Next.js :3000 ──┐ server to server,
   │ ECS service "web"   (2+ tasks)   │  ◄──────────────┘ http://web.opsflow.internal:8000
   │ ECS service "worker" (1+ tasks)  │  celery worker
   │ ECS service "beat"  (exactly 1)  │  celery beat
   │ one-off task "migrate"           │  before every deploy
   └───────┬──────────────────┬───────┘
           │ :5432            │ :6379 (TLS)
     ┌─────▼─────┐      ┌─────▼──────────────┐
     │ RDS        │      │ ElastiCache        │
     │ Postgres 18│      │ Redis OSS / Valkey │
     └───────────┘      └────────────────────┘
```

## 1. Network

- A VPC across **two availability zones**. In each AZ: one public subnet
  (ALB, NAT gateway) and one private subnet (tasks, RDS, Redis).
- Tasks need outbound access to ECR, Secrets Manager, CloudWatch Logs, the
  SMTP server and Sentry. Use a NAT gateway, or VPC endpoints for the AWS
  services plus a NAT for SMTP and Sentry.
- Security groups. Each rule allows traffic only from another group, never
  from a CIDR:

| Group | Inbound |
|---|---|
| `alb` | 443 and 80 from the internet |
| `web` | 8000 from `alb` |
| `worker` / `beat` | none |
| `db` | 5432 from `web`, `worker`, `beat` (and `migrate`, which uses `web`'s group) |
| `redis` | 6379 from `web`, `worker`, `beat` |

## 2. Data stores

**RDS for PostgreSQL 18**
- Private subnets, not publicly accessible, storage encrypted, automated
  backups on (7+ days), deletion protection on.
- Multi-AZ is worth it once real people are paged by this.
- `rds.force_ssl = 1` in the parameter group. Then add `?sslmode=require` to
  `DATABASE_URL`, or `verify-full` with the RDS CA bundle in the image.

**ElastiCache (Redis OSS or Valkey)**
- Cluster mode **disabled**: Celery and channels-redis expect a single
  endpoint.
- In-transit encryption and an AUTH token on. The URLs then start with
  `rediss://`.
- One replica in the second AZ, with automatic failover.
- Redis holds the Celery queue, including escalations scheduled minutes
  ahead. If it loses data, the overdue sweep (ADR 042, 044) re-queues escalations
  from `next_escalation_at` in Postgres within a minute. Lost invitation
  emails are not recovered; users can re-send them.

## 3. Secrets

Create these in **Secrets Manager**. The task definitions reference them, so
they never appear in the image, the repository or the console's plain
environment variables:

| Secret | Value |
|---|---|
| `opsflow/SECRET_KEY` | `python3 -c "import secrets; print(secrets.token_urlsafe(50))"` |
| `opsflow/DATABASE_URL` | `postgres://opsflow:<password>@<rds-endpoint>:5432/opsflow?sslmode=require` |
| `opsflow/CELERY_BROKER_URL` | `rediss://:<auth-token>@<redis-endpoint>:6379/0?ssl_cert_reqs=required` |
| `opsflow/CHANNEL_LAYER_URL` | same, database `/1` |
| `opsflow/REDIS_CACHE_URL` | same, database `/2` |
| `opsflow/EMAIL_URL` | `smtp+tls://<user>:<password>@email-smtp.<region>.amazonaws.com:587` (SES SMTP credentials) |
| `opsflow/SENTRY_DSN` | from the Sentry project |

URL-encode special characters in passwords. The task **execution role**
needs `secretsmanager:GetSecretValue` on `opsflow/*` and nothing broader.
The task role (what the app itself can do in AWS) needs no permissions.

## 4. Image

```bash
aws ecr create-repository --repository-name opsflow-backend --image-scanning-configuration scanOnPush=true
TAG=$(git rev-parse --short HEAD)
docker build -t <account>.dkr.ecr.<region>.amazonaws.com/opsflow-backend:$TAG ./backend
aws ecr get-login-password | docker login --username AWS --password-stdin <account>.dkr.ecr.<region>.amazonaws.com
docker push <account>.dkr.ecr.<region>.amazonaws.com/opsflow-backend:$TAG
```

Tag images with the git commit, never `latest`. A task definition then names
exactly what runs, and `RELEASE` (below) tells Sentry which commit failed.

## 5. Task definitions

All four use the same image. Common settings:

- `readonlyRootFilesystem: true`, a non-root user (the image already runs as
  uid 10001), and an empty volume at `/tmp`. This matches the hardening in
  Compose.
- Log driver `awslogs` to the group `/opsflow/<service>`. The logs are JSON
  already (`LOG_FORMAT=json` is set in the image).
- Plain environment (not secret):

| Variable | Value |
|---|---|
| `ALLOWED_HOSTS` | `api.<your-domain>` |
| `CSRF_TRUSTED_ORIGINS` | `https://api.<your-domain>` (admin login) |
| `FRONTEND_URL` | `https://app.<your-domain>` |
| `WS_ALLOWED_ORIGINS` | `https://app.<your-domain>` |
| `DEFAULT_FROM_EMAIL` | `OpsFlow <no-reply@<your-domain>>` (a verified SES identity) |
| `ADMIN_URL` | something not guessable, e.g. `ops-7f3k/` |
| `RELEASE` | the image tag |
| `SENTRY_ENVIRONMENT` | `production` |

`DEBUG` is already False in the image, so HTTPS redirect, HSTS (30 days) and
secure cookies are on. Enable `SECURE_HSTS_INCLUDE_SUBDOMAINS` and
`SECURE_HSTS_PRELOAD` only once every subdomain is HTTPS-only (ADR 053).
Preload is hard to undo.

Per service:

| Service | Command | Extra environment | Sizing to start |
|---|---|---|---|
| `web` | image default (gunicorn) | `DB_POOL=true`, `WEB_CONCURRENCY=2`, `FORWARDED_ALLOW_IPS=<VPC CIDR, e.g. 10.0.0.0/16>` | 0.5 vCPU / 1 GB, 2 tasks |
| `worker` | `celery -A config worker --loglevel INFO --concurrency 2` | none | 0.5 vCPU / 1 GB, 1 task; stop timeout 60 s |
| `beat` | `celery -A config beat --loglevel INFO --schedule /tmp/celerybeat-schedule` | none | 0.25 vCPU / 0.5 GB |
| `migrate` | `python manage.py migrate --noinput` | none | run as a one-off task |

- **`FORWARDED_ALLOW_IPS`**: the ALB's addresses change, but they are always
  inside the VPC, and only the ALB can reach port 8000 (security group).
  Uvicorn then takes the client address from the ALB's `X-Forwarded-For`, and
  throttling keys on it (ADR 054). Never use `*` here: that is only safe when
  nothing but your own proxy can reach the container, as in Compose.
- **`beat`** must never run twice, or every periodic task is queued twice.
  Set desired count 1, deployment `maximumPercent: 100` and
  `minimumHealthyPercent: 0`. A deploy then stops the old beat before
  starting the new one.
- **Container health check** for `web`:
  `["CMD", "python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/healthz', timeout=3)"]`.
  This uses liveness, not readiness, so a database outage doesn't make ECS
  restart every web task.

## 6. Load balancer

- An ACM certificate for `api.<your-domain>` and an HTTPS listener (TLS 1.2+
  policy). The HTTP listener only redirects to HTTPS.
- Target group: IP targets, port 8000, HTTP, health check path **`/readyz`**,
  matcher 200.
  - When the database or Redis is down, a task leaves rotation without being
    killed.
  - The probe's Host header is the task's private IP. That isn't in
    `ALLOWED_HOSTS`, and doesn't have to be: health checks are answered
    before host validation (`HealthCheckMiddleware`).
- **Idle timeout 3600 s.** WebSockets go through the ALB, and the default
  60 s closes quiet sockets; the client then reconnects with a new ticket.
- Route 53: an alias record `api.<your-domain>` → the ALB.

## 7. Frontend

The Next.js server (`frontend/Dockerfile`) is a separate ECS service behind
the same ALB. It holds **no secrets**: the user's JWTs live in their httpOnly
cookies, and the server only forwards them to Django (F-001).

```bash
aws ecr create-repository --repository-name opsflow-frontend --image-scanning-configuration scanOnPush=true
docker build -t <account>.dkr.ecr.<region>.amazonaws.com/opsflow-frontend:$TAG ./frontend
docker push <account>.dkr.ecr.<region>.amazonaws.com/opsflow-frontend:$TAG
```

Task definition: the same hardening as section 5 (read-only root
filesystem, `/tmp` volume; the image runs as uid 10001), 0.25 vCPU / 0.5 GB,
2 tasks, health check
`["CMD", "node", "-e", "fetch('http://127.0.0.1:3000/healthz').then(r => process.exit(r.ok ? 0 : 1), () => process.exit(1))"]`.

| Variable | Value | Why |
|---|---|---|
| `API_URL` | `http://web.opsflow.internal:8000` | Django, reached inside the VPC (ECS Service Connect or Cloud Map). Calling `https://api.<your-domain>` would leave through the NAT gateway and back in |
| `WS_PUBLIC_URL` | `wss://api.<your-domain>` | Where browsers open the live-updates socket; also goes into the CSP's `connect-src` |
| `TRUST_PROXY` | `true` | The ALB appends the client's address to X-Forwarded-For; the last entry is passed to Django, so login throttling is per user, not per frontend task (F-005) |

Changes on the Django side:
- add `web.opsflow.internal` to `ALLOWED_HOSTS` (the Host of the frontend's
  calls).
- `FORWARDED_ALLOW_IPS` is already the VPC CIDR, which includes the frontend
  tasks, so Django believes the client IP they forward.
- `FRONTEND_URL` and `WS_ALLOWED_ORIGINS` are `https://app.<your-domain>`
  (section 5).
- The web security group must accept port 8000 from the frontend's security
  group as well as from the ALB's.

Load balancer: a second target group (IP targets, port 3000, health check
`/healthz`), an ACM certificate covering `app.<your-domain>`, and a listener
rule on the host header `app.<your-domain>` → this target group. Turn on
**stickiness** (load balancer cookie, 1 hour) for this target group: token
refreshes are de-duplicated per process (F-003). Without stickiness, two
tabs refreshing at the same moment could reach two different tasks, and the
second refresh would present a refresh token Django has already rotated, so
the user would be signed out. Route 53: alias `app.<your-domain>` → the ALB.

The ALB keeps the browser's Host header, so Next.js's Server Action check
(Host must match Origin) passes. Behind any other proxy, forward the Host
header with its port (the Compose nginx uses `$http_host`, F-008).

## 8. Deploying a version

```bash
# 1. build and push the image (section 4), then register new task definition
#    revisions that point at the new tag (CI or `aws ecs register-task-definition`)

# 2. migrate first: new code may need new columns; old code must tolerate them
aws ecs run-task --cluster opsflow --launch-type FARGATE \
  --task-definition opsflow-migrate:<rev> \
  --network-configuration 'awsvpcConfiguration={subnets=[<private-a>,<private-b>],securityGroups=[<web-sg>]}'
aws ecs wait tasks-stopped --cluster opsflow --tasks <task-arn>   # then check exit code 0

# 3. roll the services
for s in web worker beat frontend; do
  aws ecs update-service --cluster opsflow --service $s --task-definition opsflow-$s:<rev>
done
```

Old and new web tasks run side by side during a rolling deploy. Migrations
must therefore be backward compatible: add a column in one release, start
using it in the next, drop old ones a release later.

**First deploy only.** Create the first admin with a one-off task, not ECS
Exec (Exec needs a writable root filesystem):
`python manage.py createsuperuser --noinput --email <you>`, with
`DJANGO_SUPERUSER_PASSWORD` injected from a temporary secret. Delete that
secret afterwards.

## 9. Operating it

- **Logs.** CloudWatch Logs Insights. One request across nginx/ALB, web and
  worker:
  ```
  fields time, logger, message, status, duration_ms
  | filter request_id = "<id from the X-Request-ID response header>"
  | sort time asc
  ```
- **Errors.** Sentry: errors from web and worker, tagged with `request_id`
  and `release`. No user data is sent: no cookies, bodies, query strings,
  local variables or SQL parameters, and the Authorization header is masked
  (ADR 056). Tracing is off by default; `SENTRY_TRACES_SAMPLE_RATE=0.1`
  samples 10% of requests.
- **Alarms worth setting first:**
  - ALB 5xx count and the target group's unhealthy host count
  - RDS free storage and CPU
  - ElastiCache memory
  - no `celery.beat` log line in 5 minutes (beat is down: no escalation
    sweep)
- **Scaling.**
  - `web`: target tracking on CPU (60%). Each task holds up to
    `DB_POOL_MAX` (10) connections per worker process, so check that
    tasks × workers × 10 stays under RDS `max_connections`.
  - `worker`: scale on CPU, or on queue length with a custom metric.

## 10. Before you call it production

- [ ] `manage.py check --deploy --fail-level WARNING` passes with the real
      environment (CI runs it with stand-in values)
- [ ] `ADMIN_URL` changed; admin users have strong passwords
- [ ] SES out of the sandbox, and SPF/DKIM set for the sending domain (or
      invitation emails go to spam)
- [ ] RDS backups restored once into a scratch instance (an untested backup
      is not a backup)
- [ ] the frontend (section 7) deployed at `FRONTEND_URL`; it calls this API
      server-side, so no CORS setup is needed (ADR 053)
- [ ] sign in at `https://app.<your-domain>`, open an incident in two tabs and
      see the second update live (WebSocket through the ALB)

## 11. Tearing it down

Costs keep running until these are deleted:
- ECS services, frontend included (set the count to 0, then delete)
- ALB
- NAT gateway (it bills by the hour even when idle)
- RDS: a final snapshot is kept unless you skip it
- ElastiCache, the ECR images and the Secrets Manager secrets (each secret
  bills monthly)

Use the AWS Pricing Calculator for your region before starting. The NAT
gateway, ALB, RDS and ElastiCache each cost money from the first hour,
whether or not anyone uses the app.
