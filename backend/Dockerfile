# syntax=docker/dockerfile:1
# OpsFlow backend image (Step 8.3). One image, several commands: web (gunicorn
# + uvicorn workers), Celery worker, Celery beat, migrate.
#
#   docker build -t opsflow-backend ./backend

ARG PYTHON_VERSION=3.13

# --- build: resolve dependencies into /app/.venv ------------------------------------
FROM python:${PYTHON_VERSION}-slim-trixie AS builder
# Pinned like any other dependency: a new uv can't change a build by surprise.
COPY --from=ghcr.io/astral-sh/uv:0.13.16 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app
# Dependencies before code: this layer is reused until uv.lock changes.
# --locked fails the build if pyproject.toml and uv.lock disagree.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --locked --no-dev --no-install-project

COPY . .
# Static files (admin, DRF, Swagger) with hashed names, served by whitenoise.
# collectstatic imports settings, which require these; nothing here connects.
RUN SECRET_KEY=collectstatic-only DEBUG=False ALLOWED_HOSTS= EMAIL_URL=consolemail:// \
    DATABASE_URL=sqlite:////tmp/unused.db STATIC_MANIFEST=true \
    /app/.venv/bin/python manage.py collectstatic --noinput \
    && /app/.venv/bin/python -m compileall -q apps config

# --- runtime: no compiler, no uv, no root ------------------------------------------------
FROM python:${PYTHON_VERSION}-slim-trixie AS runtime

RUN groupadd --system --gid 10001 opsflow \
    && useradd --system --uid 10001 --gid opsflow --no-create-home --shell /usr/sbin/nologin opsflow

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    DEBUG=False \
    STATIC_MANIFEST=true \
    LOG_FORMAT=json

WORKDIR /app
# Owned by root, run as opsflow: the app can read its code but not change it.
COPY --from=builder /app /app

USER opsflow
EXPOSE 8000
CMD ["gunicorn", "config.asgi:application", "--config", "config/gunicorn.conf.py"]
