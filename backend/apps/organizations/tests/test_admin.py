import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .factories import InvitationFactory, MembershipFactory, OrganizationFactory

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


def test_invitation_admin_is_read_only_and_hides_the_hash(admin_client):
    invitation = InvitationFactory()
    changelist = admin_client.get(reverse("admin:organizations_invitation_changelist"))
    assert changelist.status_code == 200
    assert invitation.email.encode() in changelist.content
    change = admin_client.get(
        reverse("admin:organizations_invitation_change", args=[invitation.pk])
    )
    assert change.status_code == 200
    assert invitation.token_hash.encode() not in change.content
    add = admin_client.get(reverse("admin:organizations_invitation_add"))
    assert add.status_code == 403


def test_invitation_changelist_query_count(admin_client, django_assert_max_num_queries):
    InvitationFactory.create_batch(10)
    # list_display shows organization: must be JOINed, not one query per row.
    with django_assert_max_num_queries(8):
        admin_client.get(reverse("admin:organizations_invitation_changelist"))
