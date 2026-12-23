"""Fixtures shared by every app's tests (pytest finds this file automatically)."""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    """Unauthenticated DRF test client. Log in with api_client.force_authenticate(user)."""
    return APIClient()


@pytest.fixture(autouse=True)
def _clear_cache():
    """Throttle counters live in the cache, which outlives a test; without
    this, one test's login attempts count against the next test's."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True, scope="session")
def _celery_eager():
    """Tests run tasks inline: .delay() calls the function right away, in the
    test's process and database transaction, and re-raises its exceptions.
    No broker needed. Tests that need a real worker turn this off
    (apps/core/tests/test_celery.py)."""
    from config.celery import app

    app.conf.update(task_always_eager=True, task_eager_propagates=True)
    yield


@pytest.fixture(autouse=True)
def _in_memory_channel_layer(settings):
    """WebSocket groups live in process memory during tests: no Redis.
    Changing the setting makes Channels drop its cached layer, so each test
    starts with empty groups. (apps/realtime/tests checks the Redis layer
    once, separately.)"""
    settings.CHANNEL_LAYERS = {
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    }


@pytest.fixture(autouse=True)
def _fast_password_hashing(settings):
    """Real hashers are slow on purpose (that's their job). Tests create
    hundreds of users; MD5 here cut the suite's run time by more than half.
    One test checks the production hasher (test_password_hashing.py)."""
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
