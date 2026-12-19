import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .factories import MembershipFactory, OrganizationFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize(
    "url_name",
    [
        "admin:organizations_organization_changelist",
        "admin:organizations_organization_add",
        "admin:organizations_membership_changelist",
        "admin:organizations_membership_add",
    ],
)
def test_admin_pages_load(admin_client, url_name):
    assert admin_client.get(reverse(url_name)).status_code == 200


def test_org_change_page_shows_member_inline(admin_client):
    membership = MembershipFactory()
    url = reverse(
        "admin:organizations_organization_change", args=[membership.organization.pk]
    )
    response = admin_client.get(url)
    assert response.status_code == 200
    assert membership.user.email.encode() in response.content


def test_org_changelist_shows_member_count(admin_client):
    org = OrganizationFactory(name="Acme")
    MembershipFactory.create_batch(3, organization=org)
    response = admin_client.get(reverse("admin:organizations_organization_changelist"))
    assert response.context["cl"].result_list.get(pk=org.pk)._member_count == 3


def _count_queries(client, url):
    with CaptureQueriesContext(connection) as ctx:
        assert client.get(url).status_code == 200
    return len(ctx.captured_queries)


@pytest.mark.parametrize(
    "url_name",
    [
        "admin:organizations_organization_changelist",
        "admin:organizations_membership_changelist",
    ],
)
def test_changelist_query_count_does_not_grow_with_rows(admin_client, url_name):
    """N+1 guard: 1 row and 10 rows must cost the same number of queries."""
    url = reverse(url_name)
    MembershipFactory()
    with_one = _count_queries(admin_client, url)

    MembershipFactory.create_batch(9)
    with_ten = _count_queries(admin_client, url)

    assert with_ten == with_one


def test_org_change_page_query_count_does_not_grow_with_members(admin_client):
    org = OrganizationFactory()
    url = reverse("admin:organizations_organization_change", args=[org.pk])
    MembershipFactory(organization=org)
    with_one = _count_queries(admin_client, url)

    MembershipFactory.create_batch(9, organization=org)
    with_ten = _count_queries(admin_client, url)

    assert with_ten == with_one
