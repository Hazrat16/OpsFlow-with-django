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
