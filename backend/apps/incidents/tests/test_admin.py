import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from apps.incidents import services
from apps.services.tests.factories import ServiceFactory

from .factories import IncidentFactory

pytestmark = pytest.mark.django_db


def _count_queries(client, url):
    # Warm-up request first: Django caches some lookups per process (e.g.
    # ContentType), so the first request in a process makes extra queries.
    # Without this the count depended on which tests ran before.
    client.get(url)
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(url).status_code == 200
    return len(ctx.captured_queries)


@pytest.mark.parametrize(
    "url_name",
    [
        "admin:incidents_incident_changelist",
        "admin:services_service_changelist",
        "admin:services_service_add",
    ],
)
def test_admin_pages_load(admin_client, url_name):
    assert admin_client.get(reverse(url_name)).status_code == 200


def test_incident_change_page_loads(admin_client):
    incident = services.add_comment(
        incident=IncidentFactory(), author=None, body="hello"
    ).incident  # so both inlines have a row
    url = reverse("admin:incidents_incident_change", args=[incident.pk])
    response = admin_client.get(url)
    assert response.status_code == 200
    assert b"commented" in response.content  # the timeline inline


def test_incidents_cant_be_added_in_admin(admin_client):
    # Only services.create_incident numbers incidents and writes the event.
    url = reverse("admin:incidents_incident_add")
    assert admin_client.get(url).status_code == 403


def test_lifecycle_fields_are_read_only(admin_client):
    incident = IncidentFactory()
    url = reverse("admin:incidents_incident_change", args=[incident.pk])
    form = admin_client.get(url).context["adminform"].form
    assert "status" not in form.fields
    assert "number" not in form.fields
    assert "title" in form.fields  # a typo can still be fixed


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
