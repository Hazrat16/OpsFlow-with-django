"""Phase 4.4: members, and the ownership rules (PLAN.md §3, RBAC matrix *)."""

import threading

import pytest
from django.db import connection
from django.urls import reverse

from apps.core.exceptions import Conflict
from apps.organizations import services
from apps.organizations.models import Membership

from .factories import MembershipFactory, OrganizationFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role


def list_url(org):
    return reverse("member-list", kwargs={"org_slug": org.slug})


def detail_url(membership):
    return reverse(
        "member-detail",
        kwargs={"org_slug": membership.organization.slug, "pk": membership.pk},
    )


@pytest.fixture
def org():
    return OrganizationFactory()


@pytest.fixture
def as_role(api_client, org):
    """as_role("admin") → (client logged in as a new admin of org, membership)."""

    def make(role):
        membership = MembershipFactory(organization=org, role=role)
        api_client.force_authenticate(membership.user)
        return api_client, membership

    return make


def roles(org):
    return dict(Membership.objects.filter(organization=org).values_list("pk", "role"))


class TestList:
    def test_shape(self, as_role, org):
        client, me = as_role(Role.VIEWER)
        body = client.get(list_url(org)).json()
        assert len(body["results"]) == 1
        row = body["results"][0]
        assert set(row) == {"id", "user", "role", "joined_at"}
        assert set(row["user"]) == {"id", "email", "first_name", "last_name"}

    def test_query_count(self, as_role, org, django_assert_num_queries):
        client, _ = as_role(Role.VIEWER)
        MembershipFactory.create_batch(5, organization=org)
        # membership lookup (auth) + one page of members JOIN users
        with django_assert_num_queries(2):
            client.get(list_url(org))


class TestChangeRole:
    def test_admin_changes_a_responder(self, as_role, org):
        client, _ = as_role(Role.ADMIN)
        target = MembershipFactory(organization=org, role=Role.RESPONDER)
        response = client.patch(detail_url(target), {"role": "viewer"})
        assert response.status_code == 200
        assert response.json()["role"] == "viewer"

    def test_admin_cannot_make_an_owner(self, as_role, org):
        client, _ = as_role(Role.ADMIN)
        target = MembershipFactory(organization=org, role=Role.RESPONDER)
        response = client.patch(detail_url(target), {"role": "owner"})
        assert response.status_code == 403
        assert roles(org)[target.pk] == Role.RESPONDER

    def test_admin_cannot_change_an_owner(self, as_role, org):
        client, _ = as_role(Role.ADMIN)
        owner = MembershipFactory(organization=org, role=Role.OWNER)
        response = client.patch(detail_url(owner), {"role": "viewer"})
        assert response.status_code == 403

    def test_owner_can_make_another_owner(self, as_role, org):
        client, _ = as_role(Role.OWNER)
        target = MembershipFactory(organization=org, role=Role.ADMIN)
        assert client.patch(detail_url(target), {"role": "owner"}).status_code == 200

    def test_last_owner_cannot_step_down(self, as_role, org):
        client, me = as_role(Role.OWNER)
        response = client.patch(detail_url(me), {"role": "admin"})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "last_owner"

    def test_owner_can_step_down_when_another_owner_exists(self, as_role, org):
        client, me = as_role(Role.OWNER)
        MembershipFactory(organization=org, role=Role.OWNER)
        assert client.patch(detail_url(me), {"role": "admin"}).status_code == 200

    def test_invalid_role_is_400(self, as_role, org):
        client, me = as_role(Role.OWNER)
        assert client.patch(detail_url(me), {"role": "god"}).status_code == 400


class TestRemove:
    def test_admin_removes_a_responder(self, as_role, org):
        client, _ = as_role(Role.ADMIN)
        target = MembershipFactory(organization=org, role=Role.RESPONDER)
        assert client.delete(detail_url(target)).status_code == 204
        assert target.pk not in roles(org)

    def test_admin_cannot_remove_an_owner(self, as_role, org):
        client, _ = as_role(Role.ADMIN)
        owner = MembershipFactory(organization=org, role=Role.OWNER)
        assert client.delete(detail_url(owner)).status_code == 403

    def test_responder_cannot_remove_others(self, as_role, org):
        client, _ = as_role(Role.RESPONDER)
        target = MembershipFactory(organization=org, role=Role.VIEWER)
        assert client.delete(detail_url(target)).status_code == 403

    @pytest.mark.parametrize("role", [Role.VIEWER, Role.RESPONDER, Role.ADMIN])
    def test_anyone_can_leave(self, as_role, org, role):
        client, me = as_role(role)
        assert client.delete(detail_url(me)).status_code == 204
        assert me.pk not in roles(org)

    def test_last_owner_cannot_leave(self, as_role, org):
        client, me = as_role(Role.OWNER)
        MembershipFactory(organization=org, role=Role.ADMIN)
        response = client.delete(detail_url(me))
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "last_owner"

    def test_owner_can_leave_when_another_owner_exists(self, as_role, org):
        client, me = as_role(Role.OWNER)
        MembershipFactory(organization=org, role=Role.OWNER)
        assert client.delete(detail_url(me)).status_code == 204


@pytest.mark.django_db(transaction=True)
def test_two_owners_demoting_each_other_at_once_leaves_one_owner():
    """The race _lock_owner_ids exists for. Two threads, two DB connections,
    really concurrent transactions (transaction=True: no wrapping test
    transaction, so each thread's commit is real)."""
    org = OrganizationFactory()
    a = MembershipFactory(organization=org, role=Role.OWNER)
    b = MembershipFactory(organization=org, role=Role.OWNER)
    results = {}
    start = threading.Barrier(2)

    def demote(target, actor, key):
        try:
            start.wait()  # both threads begin together
            services.change_role(membership=target, role=Role.ADMIN, actor=actor)
            results[key] = "ok"
        except Conflict:
            results[key] = "conflict"
        finally:
            connection.close()  # each thread has its own connection

    threads = [
        threading.Thread(target=demote, args=(a, b, "a")),
        threading.Thread(target=demote, args=(b, a, "b")),
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results.values()) == ["conflict", "ok"]
    assert Membership.objects.filter(organization=org, role=Role.OWNER).count() == 1
