import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.services.tests.factories import ServiceFactory

from .factories import IncidentFactory

pytestmark = pytest.mark.django_db


def _count_queries(client, url):
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(url).status_code == 200
    return len(ctx.captured_queries)


@pytest.mark.parametrize(
    "url_name",
    [
        "admin:incidents_incident_changelist",
        "admin:incidents_incident_add",
        "admin:services_service_changelist",
        "admin:services_service_add",
    ],
)
def test_admin_pages_load(admin_client, url_name):
    assert admin_client.get(reverse(url_name)).status_code == 200


def test_incident_change_page_loads(admin_client):
    incident = IncidentFactory()
    url = reverse("admin:incidents_incident_change", args=[incident.pk])
    assert admin_client.get(url).status_code == 200


@pytest.mark.parametrize(
    ("url_name", "factory"),
    [
        ("admin:incidents_incident_changelist", IncidentFactory),
        ("admin:services_service_changelist", ServiceFactory),
    ],
)
def test_changelist_query_count_does_not_grow_with_rows(
    admin_client, url_name, factory
):
    url = reverse(url_name)
    factory()
    with_one = _count_queries(admin_client, url)

    factory.create_batch(9)
    with_ten = _count_queries(admin_client, url)

    assert with_ten == with_one
