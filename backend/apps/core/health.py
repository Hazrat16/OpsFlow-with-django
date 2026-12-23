"""/healthz and /readyz: for the load balancer and the orchestrator.

    /healthz  liveness: the process answers. No dependencies checked, so a
              database outage doesn't make the orchestrator kill and
              restart every web container (which wouldn't fix anything).
    /readyz   readiness: can this instance serve traffic? Checks the
              database and Redis; 503 if not, so the load balancer stops
              sending requests here until they're back.

Answered by HealthCheckMiddleware, first in MIDDLEWARE, so before Django
validates the Host header: an AWS load balancer probes with the target's
private IP as Host, a container check with 127.0.0.1, and neither belongs in
ALLOWED_HOSTS. Also before the access log and the HTTPS redirect (probes are
plain HTTP inside the network, every few seconds). No authentication, no
throttling, nothing tenant-specific: failures are logged, the response says
only which check failed.
"""

import logging

import redis
from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from django.views.decorators.http import require_GET

log = logging.getLogger(__name__)


@require_GET
def healthz(request):
    return JsonResponse({"status": "ok"})


def _check_database():
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")


def _check_redis():
    # The broker; the channel layer and cache use the same server.
    client = redis.Redis.from_url(
        settings.CELERY_BROKER_URL, socket_connect_timeout=1, socket_timeout=1
    )
    try:
        client.ping()
    finally:
        client.close()


CHECKS = {"database": _check_database, "redis": _check_redis}


@require_GET
def readyz(request):
    results = {}
    for name, check in CHECKS.items():
        try:
            check()
            results[name] = "ok"
        except Exception:
            log.exception("Readiness check %s failed", name)
            results[name] = "error"
    ready = all(v == "ok" for v in results.values())
    return JsonResponse(
        {"status": "ok" if ready else "unavailable", "checks": results},
        status=200 if ready else 503,
    )


PROBES = {"/healthz": healthz, "/readyz": readyz}


class HealthCheckMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if probe := PROBES.get(request.path_info):
            return probe(request)
        return self.get_response(request)
