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
