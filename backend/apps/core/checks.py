"""Project checks for `manage.py check --deploy` (Step 8.2)."""

from django.conf import settings
from django.core.checks import Tags, Warning, register

PER_PROCESS_CACHES = {
    "django.core.cache.backends.locmem.LocMemCache",
    "django.core.cache.backends.dummy.DummyCache",
}


@register(Tags.security, deploy=True)
def check_shared_cache(app_configs=None, **kwargs):
    """Login throttling counts in the cache. A per-process cache under
    several gunicorn workers multiplies the limit by the worker count."""
    backend = settings.CACHES["default"]["BACKEND"]
    if backend in PER_PROCESS_CACHES:
        return [
            Warning(
                "The default cache is per-process, so rate limits are counted "
                "separately in every worker.",
                hint="Set REDIS_CACHE_URL.",
                id="opsflow.W001",
            )
        ]
    return []
