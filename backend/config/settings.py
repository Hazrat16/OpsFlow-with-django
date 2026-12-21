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
]
INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

# Must be set before the first `migrate`: every FK to users is built from it.
AUTH_USER_MODEL = "accounts.User"

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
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


# Database
# https://docs.djangoproject.com/en/6.1/ref/settings/#databases

# Parsed from DATABASE_URL, e.g. postgres://user:pass@localhost:5432/opsflow
DATABASES = {"default": env.db("DATABASE_URL")}
# Reuse DB connections across requests instead of reconnecting every time.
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
    # the cache: per-process memory now, Redis in Phase 6.
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.ScopedRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"auth": env("AUTH_THROTTLE_RATE", default="20/min")},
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
    },
}


# Password validation
# https://docs.djangoproject.com/en/6.1/ref/settings/#auth-password-validators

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
STATIC_ROOT = BASE_DIR / "staticfiles"  # `collectstatic` target (Phase 8)


# Email
# https://docs.djangoproject.com/en/6.1/topics/email/#topic-email-configuration

MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    },
}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="OpsFlow <no-reply@localhost>")

# Where the Next.js app runs; used to build links in emails (invitations).
FRONTEND_URL = env("FRONTEND_URL", default="http://localhost:3000")
INVITATION_TTL = timedelta(days=7)
