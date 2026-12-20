"""Fixtures shared by every app's tests (pytest finds this file automatically)."""

import pytest
from rest_framework.test import APIClient


@pytest.fixture
def api_client():
    """Unauthenticated DRF test client. Log in with api_client.force_authenticate(user)."""
    return APIClient()
