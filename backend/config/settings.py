"""
Django settings for OpsFlow.

Every value that differs between environments (secrets, hosts, database)
comes from environment variables, loaded from `.env` in development.
See `.env.example` for the full list.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/topics/settings/

For the full list of settings and their values, see
https://docs.djangoproject.com/en/6.1/ref/settings/
"""

from datetime import timedelta
from pathlib import Path

import environ
from celery.schedules import crontab

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

# (type, default) pairs. Anything not listed here has NO default: if it is
# missing, startup fails with ImproperlyConfigured. That's intentional.
env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, []),
)
# Real environment variables win over .env (read_env never overrides them),
# so Docker/CI/AWS can inject values without a file.
environ.Env.read_env(BASE_DIR / ".env")


SECRET_KEY = env("SECRET_KEY")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")


# Application definition

DJANGO_APPS = [
    # First, so `manage.py runserver` is Daphne's ASGI server (HTTP and
    # WebSockets) instead of Django's WSGI-only one. Dev server only; Phase 8
    # serves production with uvicorn workers.
    "daphne",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]
THIRD_PARTY_APPS = [
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    # Stores issued refresh tokens and the ones revoked (logout, rotation).
    "rest_framework_simplejwt.token_blacklist",
]
LOCAL_APPS = [
    "apps.core",
    "apps.accounts",
    "apps.organizations",
    "apps.services",
    "apps.incidents",
    "apps.schedules",
    "apps.escalation",
    "apps.notifications",
    "apps.realtime",
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# Must be set before the first `migrate`: every FK to users is built from it.
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    # /healthz and /readyz, before Host validation, logging and redirects
    # (load balancer probes; apps/core/health.py).
    "apps.core.health.HealthCheckMiddleware",
    # Next: every log line, including the ones below, gets the request id.
    "apps.core.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    # Serves collected static files (admin, API docs) from the app itself:
    # no nginx volume to keep in sync, and it works the same on ECS.
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"  # HTTP + WebSockets (Phase 7)


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

# Parsed from DATABASE_URL, e.g. postgres://user:pass@localhost:5432/opsflow
DATABASES = {"default": env.db("DATABASE_URL")}
if env.bool("DB_POOL", default=False):
    # Production (ASGI): a psycopg connection pool. Django's persistent
    # connections (CONN_MAX_AGE) are per thread, and under ASGI every
    # request can run on a different thread, so they'd pile up unused. The
    # pool lends a connection per query batch and takes it back.
    DATABASES["default"]["CONN_MAX_AGE"] = 0  # required with the pool
    DATABASES["default"]["OPTIONS"] = {
        "pool": {
            "min_size": env.int("DB_POOL_MIN", default=2),
            "max_size": env.int("DB_POOL_MAX", default=10),
            "timeout": 10,
        }
    }
else:
    # Dev (runserver, tests): reuse a connection across requests.
    DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True


# Django REST Framework
# Secure by default: every endpoint requires a logged-in user unless a view
# explicitly opts out. DRF's own default is AllowAny.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        # The API's auth: "Authorization: Bearer <access token>" (ADR 026).
        # First in the list, so an anonymous request gets 401 with a
        # "WWW-Authenticate: Bearer" header.
        "rest_framework_simplejwt.authentication.JWTAuthentication",
        # Admin login session, so the browsable API and Swagger UI work after
        # logging in at /admin/. Unsafe methods need the CSRF token.
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    # JSON in only. With form data, DRF treats a missing boolean as an
    # unchecked HTML checkbox (False), silently overriding model defaults.
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    # APIClient sends JSON unless a test says otherwise (its default is multipart).
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    # Every error: {"error": {"code", "message", "details"}} (ADR 023).
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    # Every list: {"next", "previous", "results"} (ADR 024).
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.CursorPagination",
    # Each backend only acts if the view opts in: filterset_fields /
    # filterset_class, search_fields, ordering_fields.
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "apps.core.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Only views that set `throttle_scope` are throttled (login, register,
    # invitation accept: the endpoints worth brute-forcing). Counters live in
    # the cache (REDIS_CACHE_URL in production; see the Cache section).
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "auth": env("AUTH_THROTTLE_RATE", default="20/min"),
        "ws_ticket": env("WS_TICKET_THROTTLE_RATE", default="30/min"),
    },
    # Throttles key anonymous clients by IP. DRF's default (None) takes that
    # IP from the X-Forwarded-For header as sent, so a client could rotate a
    # fake header and never hit the login limit. 0 = always REMOTE_ADDR; the
    # one place that decides which proxy to believe is the ASGI server
    # (uvicorn's FORWARDED_ALLOW_IPS), which rewrites REMOTE_ADDR (ADR 054).
    "NUM_PROXIES": 0,
}

# JWT (Phase 4.1). Short-lived access tokens; long-lived refresh tokens that
# are single-use: every refresh returns a new one and blacklists the old one,
# so a stolen refresh token stops working as soon as either party uses it.
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "AUTH_HEADER_TYPES": ("Bearer",),
    # SIGNING_KEY defaults to SECRET_KEY. Anyone with it can mint tokens for
    # any user: it's as sensitive as the database password.
}

# OpenAPI schema (Phase 3.5). The frontend generates its TypeScript types
# from it (PLAN.md §6, F0).
SPECTACULAR_SETTINGS = {
    "TITLE": "OpsFlow API",
    "DESCRIPTION": "Incident management and on-call. Errors use one envelope: "
    '{"error": {"code", "message", "details"}}.',
    "VERSION": "1.0.0",
    # Don't list /api/schema/ itself as an endpoint in the schema.
    "SERVE_INCLUDE_SCHEMA": False,
    # Separate request/response components (ServiceRequest vs Service), so
    # read-only fields like `id` aren't required in the TS request types.
    "COMPONENT_SPLIT_REQUEST": True,
    # The schema describes endpoints, never data, and our API isn't secret:
    # public, so tooling (openapi-typescript) can fetch it. Every endpoint it
    # describes still requires auth.
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    # Two "role" fields with different choices (all roles; invitable roles):
    # name their enums, or spectacular invents "RoleE79Enum".
    "ENUM_NAME_OVERRIDES": {
        "MembershipRoleEnum": "apps.organizations.models.MembershipRole",
        "InvitationRoleEnum": "apps.organizations.models.INVITABLE_ROLES",
        "IncidentStatusEnum": "apps.incidents.models.IncidentStatus",
        "IncidentSeverityEnum": "apps.incidents.models.IncidentSeverity",
        "IncidentEventKindEnum": "apps.incidents.models.IncidentEventKind",
        "OnCallSourceEnum": ["override", "rotation", "none"],
    },
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

# Argon2 first (Django's recommendation; memory-hard, so GPU cracking is
# expensive). The others stay so existing PBKDF2 hashes still verify; Django
# re-hashes them with Argon2 at the user's next successful login.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# Internationalization
# https://docs.djangoproject.com/en/6.1/topics/i18n/

LANGUAGE_CODE = "en-us"

TIME_ZONE = "UTC"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/6.1/howto/static-files/

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"  # `collectstatic` target
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        # In the image: hashed file names (app.4f2a1c.css) + gzip/brotli,
        # served with "cache forever" headers. Needs collectstatic first, so
        # dev and tests use the plain storage.
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
        if env.bool("STATIC_MANIFEST", default=False)
        else "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

# EMAIL_URL, e.g. smtp+tls://user:password@smtp.example.com:587
# (URL-encode special characters in the password). With DEBUG on it defaults
# to printing mail to the console. With DEBUG off it is required: console mail
# in production writes invitation links (secrets) into the logs, so that needs
# an explicit EMAIL_URL=consolemail:// (as the local Compose stack does), and
# `check --deploy` still flags it (Django's mail.E001).
_email = env.email_url(
    "EMAIL_URL", default="consolemail://" if DEBUG else environ.Env.NOTSET
)
MAILERS = {
    "default": {
        "BACKEND": _email["EMAIL_BACKEND"],
        "OPTIONS": {
            key: value
            for key, value in {
                "host": _email.get("EMAIL_HOST"),
                "port": _email.get("EMAIL_PORT"),
                "username": _email.get("EMAIL_HOST_USER"),
                "password": _email.get("EMAIL_HOST_PASSWORD"),
                "use_tls": _email.get("EMAIL_USE_TLS"),
                "use_ssl": _email.get("EMAIL_USE_SSL"),
                "timeout": 10 if _email.get("EMAIL_HOST") else None,
            }.items()
            if value is not None
        },
    },
}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="OpsFlow <no-reply@localhost>")

# Where the Next.js app runs; used to build links in emails (invitations).
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:3000")
INVITATION_TTL = timedelta(days=7)


# Celery (background tasks)
# https://docs.celeryq.dev/en/stable/django/first-steps-with-django.html
#
# Broker: where task *messages* wait for a worker (Redis lists).
# Result backend: where *return values* are stored, for a caller that waits
# on them. Nobody here waits for a task's return value (tasks write to the
# database), so there is no result backend and results are not stored.
CELERY_BROKER_URL = env("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
# Acknowledge a message after the task finishes, not when it starts: if the
# worker dies mid-task, Redis hands the message to another worker. So a task
# can run twice, and every task must be idempotent (ADR 039).
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
# Take one message at a time: with acks_late, a prefetched message would sit
# in a busy worker instead of going to an idle one.
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
# Keep Django's LOGGING (JSON, request ids) in the worker; by default Celery
# replaces the root logger's handlers with its own format.
CELERY_WORKER_HIJACK_ROOT_LOGGER = False
# Redis "visibility timeout": a message not acknowledged within this time is
# delivered again. Tasks scheduled with a countdown (escalations) wait in the
# worker unacknowledged, so this must be longer than the longest countdown.
# Escalation delays are capped at 24 h (escalation.models.MAX_DELAY_MINUTES).
CELERY_BROKER_TRANSPORT_OPTIONS = {"visibility_timeout": 25 * 60 * 60}
CELERY_TASK_TIME_LIMIT = 5 * 60  # hard kill: a stuck task can't hold a worker forever
CELERY_TASK_SOFT_TIME_LIMIT = 4 * 60

# Periodic tasks, put on the queue by `celery -A config beat` (exactly one
# beat process; any worker runs them). Times are CELERY_TIMEZONE (UTC).
CELERY_BEAT_SCHEDULE = {
    "resume-overdue-escalations": {
        "task": "apps.escalation.engine.resume_overdue_escalations",
        "schedule": 60.0,  # seconds
    },
    "delete-expired-invitations": {
        "task": "apps.organizations.tasks.delete_expired_invitations",
        "schedule": crontab(hour=3, minute=0),
    },
    "purge-old-notifications": {
        "task": "apps.notifications.tasks.purge_old_notifications",
        "schedule": crontab(hour=3, minute=15),
    },
    "flush-expired-tokens": {
        "task": "apps.accounts.tasks.flush_expired_tokens",
        "schedule": crontab(hour=3, minute=30),
    },
    "delete-used-ws-tickets": {
        "task": "apps.realtime.tasks.delete_old_tickets",
        "schedule": crontab(hour=3, minute=45),
    },
}


# Channels (WebSockets)
# https://channels.readthedocs.io/
#
# The channel layer carries messages *between processes*: a request handled
# by one server process calls group_send("org.<id>", ...), and every process
# holding a WebSocket in that group receives it. Redis DB 1, apart from
# Celery's queue in DB 0.
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            "hosts": [env("CHANNEL_LAYER_URL", default="redis://localhost:6379/1")]
        },
    },
}
# A WebSocket ticket is good for one connection, within this time.
WS_TICKET_TTL = timedelta(seconds=30)
# Pages allowed to open a WebSocket (the Origin header). The browser always
# sends it on a WebSocket handshake, and a page can't fake it. Defence in
# depth: a ticket is needed anyway, and no cookie authenticates a socket.
WS_ALLOWED_ORIGINS = env.list("WS_ALLOWED_ORIGINS", default=[FRONTEND_URL])


# Cache. Throttle counters live here, so with several server processes it
# must be shared (Redis), or each process counts on its own and "20/min"
# becomes "20/min per process". Dev and tests: in-process memory.
if CACHE_URL := env("REDIS_CACHE_URL", default=""):
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.redis.RedisCache",
            "LOCATION": CACHE_URL,
        }
    }


# Security (Phase 8.2): `manage.py check --deploy` is clean with DEBUG off.
# OpsFlow always runs behind a TLS-terminating proxy (nginx, a load
# balancer), which talks plain HTTP to Django and says so in a header.
_behind_tls = not DEBUG
# Trust X-Forwarded-Proto only because the proxy always sets it (nginx.conf
# overwrites whatever the client sent). Without a proxy this would let a
# client claim HTTPS.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https") if _behind_tls else None
SECURE_SSL_REDIRECT = env.bool("SECURE_SSL_REDIRECT", default=_behind_tls)
# HSTS: browsers refuse plain HTTP for this host for this long. Start
# short; raise once HTTPS is known to work everywhere (it can't be undone
# for browsers that have already seen it).
SECURE_HSTS_SECONDS = env.int(
    "SECURE_HSTS_SECONDS", default=0 if DEBUG else 60 * 60 * 24 * 30
)
# These two are decisions about the whole domain, not this app: every
# subdomain must serve HTTPS before includeSubDomains, and preload is
# effectively permanent. Off until someone owns that decision; set them in
# the environment then. Their check warnings are silenced on purpose (ADR 053).
SECURE_HSTS_INCLUDE_SUBDOMAINS = env.bool(
    "SECURE_HSTS_INCLUDE_SUBDOMAINS", default=False
)
SECURE_HSTS_PRELOAD = env.bool("SECURE_HSTS_PRELOAD", default=False)
SILENCED_SYSTEM_CHECKS = [
    check
    for check, enabled in [
        ("security.W005", SECURE_HSTS_INCLUDE_SUBDOMAINS),
        ("security.W021", SECURE_HSTS_PRELOAD),
    ]
    if not enabled
]
SESSION_COOKIE_SECURE = _behind_tls
CSRF_COOKIE_SECURE = _behind_tls
# Admin login over HTTPS from the API's own domain (CSRF checks the Origin).
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
# Defaults made explicit: no MIME sniffing, no framing, same-origin referrer.
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
# Where the admin lives: change it in production to cut automated scanning.
ADMIN_URL = env("ADMIN_URL", default="admin/")


# Logging (Phase 8.5). LOG_FORMAT=json in containers (one JSON object per
# line, with request_id); readable text in a terminal.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "apps.core.logging.RequestIDFilter"}},
    "formatters": {
        "json": {"()": "apps.core.logging.JsonFormatter"},
        "text": {
            "format": "%(asctime)s %(levelname)s %(name)s [%(request_id)s] %(message)s"
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["request_id"],
            "formatter": env("LOG_FORMAT", default="text"),
        },
    },
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", default="INFO")},
    "loggers": {
        # Our access log (RequestIDMiddleware) replaces these two.
        "django.server": {"level": "WARNING"},
        "uvicorn.access": {"level": "WARNING"},
        # 4xx are normal API traffic; the access log already has them.
        "django.request": {"level": "ERROR"},
    },
}


# Sentry (Phase 8.5): errors and their context, grouped, with alerts.
if SENTRY_DSN := env("SENTRY_DSN", default=""):
    from config.sentry import init_sentry

    init_sentry(
        dsn=SENTRY_DSN,
        environment=env("SENTRY_ENVIRONMENT", default="production"),
        release=env("RELEASE", default=None),
        traces_sample_rate=env.float("SENTRY_TRACES_SAMPLE_RATE", default=0.0),
    )
