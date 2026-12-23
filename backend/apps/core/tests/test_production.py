"""Phase 8.2 + 8.5: production settings, request ids, structured logs,
health checks, Sentry."""

import json
import logging
import os
import runpy
import secrets
import subprocess
import sys
from pathlib import Path

import pytest
import redis
import sentry_sdk
from asgiref.sync import async_to_sync
from celery.signals import before_task_publish
from django.db import connection
from django.test import override_settings

from apps.core import checks, health
from apps.core.logging import JsonFormatter, RequestIDFilter
from apps.core.request_id import get_request_id, reset_request_id, set_request_id
from apps.organizations.tests.factories import MembershipFactory
from config.celery import app as celery_app
from config.sentry import init_sentry
from config.workers import OpsFlowUvicornWorker

BACKEND = Path(__file__).resolve().parents[3]
PROD_ENV = {
    "DEBUG": "False",
    "SECRET_KEY": secrets.token_urlsafe(50),
    "ALLOWED_HOSTS": "api.example.com",
    "EMAIL_URL": "smtp+tls://mailer:p%40ss@smtp.example.com:587",
    "REDIS_CACHE_URL": "redis://localhost:6379/2",
}


def manage(*args: str, **env_changes: str | None) -> subprocess.CompletedProcess:
    """manage.py in a fresh process (settings are read once per process),
    with PROD_ENV plus env_changes; a None value removes the variable."""
    env = {**os.environ, **PROD_ENV, **env_changes}
    return subprocess.run(
        [sys.executable, "manage.py", *args],
        cwd=BACKEND,
        env={k: v for k, v in env.items() if v is not None},
        capture_output=True,
        text=True,
        timeout=60,
    )


DEPLOY_CHECK = ("check", "--deploy", "--fail-level", "WARNING")


# -- 8.2 security --------------------------------------------------------------------


def test_check_deploy_is_clean_with_production_settings():
    result = manage(*DEPLOY_CHECK)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize(
    ("change", "check_id"),
    [
        ({"REDIS_CACHE_URL": None}, "opsflow.W001"),  # per-process throttle counters
        # Django 6.1's own: console mail would put invitation links in the logs
        ({"EMAIL_URL": "consolemail://"}, "mail.E001"),
    ],
)
def test_check_deploy_catches(change, check_id):
    result = manage(*DEPLOY_CHECK, **change)
    assert result.returncode == 1
    assert check_id in result.stderr


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        # Empty, not absent: backend/.env would fill an absent SECRET_KEY in
        # (real variables win over the file, so this is what CI/AWS sees).
        ("SECRET_KEY", ""),
        ("EMAIL_URL", None),  # absent: no console fallback with DEBUG off
    ],
)
def test_production_refuses_to_start_without(variable, value):
    result = manage("check", **{variable: value})
    assert result.returncode != 0
    assert variable in result.stderr


def test_production_settings_values():
    code = (
        "from django.conf import settings as s; import json; print(json.dumps({"
        "'redirect': s.SECURE_SSL_REDIRECT, 'hsts': s.SECURE_HSTS_SECONDS,"
        "'cookies': [s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE],"
        "'proxy': s.SECURE_PROXY_SSL_HEADER, 'mail': s.MAILERS['default']}))"
    )
    result = manage("shell", "--verbosity", "0", "-c", code)
    values = json.loads(result.stdout)
    assert values["redirect"] is True
    assert values["hsts"] >= 60 * 60 * 24 * 30
    assert values["cookies"] == [True, True]
    assert values["proxy"] == ["HTTP_X_FORWARDED_PROTO", "https"]
    assert values["mail"] == {
        "BACKEND": "django.core.mail.backends.smtp.EmailBackend",
        "OPTIONS": {
            "host": "smtp.example.com",
            "port": 587,
            "username": "mailer",
            "password": "p@ss",
            "use_tls": True,
            "timeout": 10,
        },
    }


@pytest.mark.django_db
def test_security_headers(client):
    response = client.get("/api/v1/orgs/")
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["X-Frame-Options"] == "DENY"
    assert response["Referrer-Policy"] == "same-origin"


@override_settings(SECURE_SSL_REDIRECT=True)
def test_health_checks_are_not_redirected_to_https(client):
    assert client.get("/healthz").status_code == 200
    assert client.get("/api/schema/").status_code == 301  # everything else is


# -- 8.5 request ids and logs -----------------------------------------------------------


@pytest.mark.django_db
class TestRequestId:
    def test_generated_and_returned(self, client):
        response = client.get("/api/v1/orgs/")
        assert len(response["X-Request-ID"]) == 32

    def test_proxy_id_is_kept(self, client):
        response = client.get(
            "/api/v1/orgs/", headers={"X-Request-ID": "nginx-abc.123"}
        )
        assert response["X-Request-ID"] == "nginx-abc.123"

    @pytest.mark.parametrize(
        "bad", ["a b", "x" * 65, "abc\r\nSet-Cookie: x=1", "<script>"]
    )
    def test_invalid_incoming_ids_are_replaced(self, client, bad):
        assert (
            client.get("/api/v1/orgs/", headers={"X-Request-ID": bad})["X-Request-ID"]
            != bad
        )

    def test_access_log_line(self, client, caplog):
        member = MembershipFactory()
        client.force_login(member.user)
        with caplog.at_level(logging.INFO, logger="opsflow.access"):
            response = client.get(f"/api/v1/orgs/{member.organization.slug}/?secret=1")
        [record] = [r for r in caplog.records if r.name == "opsflow.access"]
        assert (record.method, record.path, record.status) == (
            "GET",
            f"/api/v1/orgs/{member.organization.slug}/",  # no query string
            200,
        )
        assert record.user_id == str(member.user.pk)
        assert record.duration_ms >= 0
        assert response["X-Request-ID"]

    def test_id_is_cleared_after_the_request(self, client):
        client.get("/api/v1/orgs/")
        assert get_request_id() is None


def test_json_log_format():
    token = set_request_id("req-1")
    try:
        record = logging.makeLogRecord(
            {
                "name": "opsflow.test",
                "levelname": "INFO",
                "msg": "paged %s",
                "args": ("alice",),
            }
        )
        record.incident = 42  # extra={"incident": 42}
        RequestIDFilter().filter(record)
        line = json.loads(JsonFormatter().format(record))
    finally:
        reset_request_id(token)
    assert line["message"] == "paged alice"
    assert line["request_id"] == "req-1"
    assert line["incident"] == 42
    assert {"time", "level", "logger"} <= set(line)


@celery_app.task(name="tests.which_request")
def which_request():
    return get_request_id()


def test_publishing_attaches_the_request_id():
    """A worker reads the id from the message headers, set at publish time."""
    headers = {}
    token = set_request_id("req-from-view")
    try:
        before_task_publish.send(
            sender="tests.which_request", headers=headers, body=None
        )
    finally:
        reset_request_id(token)
    assert headers == {"request_id": "req-from-view"}


def test_worker_restores_the_request_id_from_headers():
    # eager runs prerun/postrun like a worker; headers become task.request attrs
    result = which_request.apply(headers={"request_id": "req-from-view"})
    assert result.get() == "req-from-view"
    assert get_request_id() is None  # reset after the task


def test_task_without_a_request_gets_its_own_id():
    assert len(which_request.apply().get()) == 32


# -- 8.5 health -------------------------------------------------------------------------


@pytest.mark.django_db
class TestHealth:
    def test_liveness_needs_nothing(self, client, monkeypatch):
        monkeypatch.setitem(health.CHECKS, "database", lambda: 1 / 0)
        assert client.get("/healthz").json() == {"status": "ok"}

    def test_ready(self, client, monkeypatch):
        monkeypatch.setitem(health.CHECKS, "redis", lambda: None)  # no Redis needed
        response = client.get("/readyz")
        assert response.status_code == 200
        assert response.json() == {
            "status": "ok",
            "checks": {"database": "ok", "redis": "ok"},
        }

    def test_not_ready_says_what_without_details(self, client, monkeypatch, caplog):
        def down():
            raise ConnectionError("redis at 10.0.3.7:6379 refused")

        monkeypatch.setitem(health.CHECKS, "redis", down)
        response = client.get("/readyz")
        assert response.status_code == 503
        assert response.json()["checks"]["redis"] == "error"
        assert "10.0.3.7" not in response.content.decode()  # logged, not returned
        assert "10.0.3.7" in caplog.text

    def test_database_check_really_queries(self):
        health._check_database()
        assert connection.is_usable()

    def test_post_not_allowed(self, client):
        assert client.post("/healthz").status_code == 405


class TestHealthBehindALoadBalancer:
    """ALB health checks send the target's private IP as Host, container
    checks send 127.0.0.1: neither is in ALLOWED_HOSTS."""

    @pytest.fixture(autouse=True)
    def _production_hosts(self, settings):
        settings.ALLOWED_HOSTS = ["api.example.com"]

    @pytest.mark.django_db
    @pytest.mark.parametrize("path", ["/healthz", "/readyz"])
    def test_answered_whatever_the_host(self, client, monkeypatch, path):
        monkeypatch.setitem(health.CHECKS, "redis", lambda: None)
        assert client.get(path, HTTP_HOST="10.0.1.23").status_code == 200

    @pytest.mark.django_db
    def test_everything_else_still_checks_the_host(self, client):
        assert client.get("/api/schema/", HTTP_HOST="10.0.1.23").status_code == 400
        assert client.get("/healthz/", HTTP_HOST="10.0.1.23").status_code == 400

    def test_probes_are_not_access_logged(self, client, caplog):
        with caplog.at_level(logging.INFO, logger="opsflow.access"):
            client.get("/healthz", HTTP_HOST="10.0.1.23")
        assert not [r for r in caplog.records if r.name == "opsflow.access"]


# -- 8.5 Sentry ---------------------------------------------------------------------------


@pytest.fixture
def sentry_events():
    """Sentry with a fake transport: events are collected, not sent."""
    events = []

    class Capture(sentry_sdk.transport.Transport):
        def capture_envelope(self, envelope):
            for item in envelope.items:
                if item.type == "event":
                    events.append(item.payload.json)

    init_sentry(
        dsn="https://public@sentry.example.invalid/1",
        environment="test",
        release="abc123",
        traces_sample_rate=0.0,
        transport=Capture,
    )
    yield events
    sentry_sdk.get_client().close()
    sentry_sdk.init()  # back to the no-op client


async def asgi_get(path: str, query: str, headers: dict[str, str]) -> int:
    """One HTTP request through config.asgi.application, as uvicorn sends it.
    (Django's test client skips the ASGI layer, where Sentry reads the URL,
    query string and headers.)"""
    from asgiref.testing import ApplicationCommunicator

    from config.asgi import application

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": "",
        "headers": [(b"host", b"localhost")]
        + [(k.lower().encode(), v.encode()) for k, v in headers.items()],
        "client": ("127.0.0.1", 50000),
        "server": ("localhost", 80),
    }
    app = ApplicationCommunicator(application, scope)
    await app.send_input({"type": "http.request", "body": b"", "more_body": False})
    start = await app.receive_output(timeout=5)
    await app.receive_output(timeout=5)  # body
    return start["status"]


@override_settings(ROOT_URLCONF="apps.core.tests.urls_broken")
def test_unhandled_error_reaches_sentry_without_pii(sentry_events):
    status = async_to_sync(asgi_get)(
        "/broken",
        "ticket=from-query",  # WebSocket tickets travel in query strings
        {"Authorization": "Bearer secret-token", "X-Request-ID": "req-9"},
    )
    sentry_sdk.flush()
    assert status == 500
    [event] = sentry_events
    assert event["exception"]["values"][0]["value"] == "boom"
    assert event["tags"]["request_id"] == "req-9"
    assert event["environment"] == "test" and event["release"] == "abc123"
    # The request is described (method, URL, safe headers)...
    assert event["request"]["url"].endswith("/broken")
    assert event["request"]["headers"]["x-request-id"] == "req-9"
    # ...without what could identify or authenticate someone.
    sent = json.dumps(event)
    assert "secret-token" not in sent  # Authorization masked
    assert "from-query" not in sent  # no query strings
    assert "hunter2" not in sent  # no local variables
    assert "user" not in event


# -- in-process versions of what the subprocess tests cover ---------------------------


class TestSharedCacheCheck:
    def test_per_process_cache_is_flagged(self):
        [warning] = checks.check_shared_cache()
        assert warning.id == "opsflow.W001"

    @override_settings(
        CACHES={
            "default": {
                "BACKEND": "django.core.cache.backends.redis.RedisCache",
                "LOCATION": "redis://localhost:6379/2",
            }
        }
    )
    def test_redis_cache_passes(self):
        assert checks.check_shared_cache() == []


class TestRedisCheck:
    def test_reaches_the_broker(self):
        try:
            health._check_redis()
        except redis.ConnectionError:
            pytest.skip("Redis isn't running (docker compose up -d redis)")

    @override_settings(CELERY_BROKER_URL="redis://127.0.0.1:1/0")  # nothing listens
    def test_fails_fast_when_down(self):
        with pytest.raises(redis.ConnectionError):
            health._check_redis()


def test_json_log_includes_the_traceback():
    try:
        raise ZeroDivisionError("division by zero")
    except ZeroDivisionError:
        record = logging.getLogger("opsflow.test").makeRecord(
            "opsflow.test", logging.ERROR, __file__, 1, "failed", (), sys.exc_info()
        )
    line = json.loads(JsonFormatter().format(record))
    assert "ZeroDivisionError" in line["exception"]


def test_gunicorn_config_loads_and_hardens_uvicorn():
    """The file gunicorn reads in the image: valid, and pointing at our worker."""
    from gunicorn.config import Config

    cfg = Config()
    namespace = runpy.run_path(str(BACKEND / "config" / "gunicorn.conf.py"))
    for key in ("bind", "workers", "worker_class", "timeout", "forwarded_allow_ips"):
        cfg.set(key, namespace[key])
    assert cfg.worker_class is OpsFlowUvicornWorker
    assert cfg.forwarded_allow_ips == ["127.0.0.1"]  # trust nobody by default
    assert OpsFlowUvicornWorker.CONFIG_KWARGS["server_header"] is False
    assert OpsFlowUvicornWorker.CONFIG_KWARGS["lifespan"] == "off"
