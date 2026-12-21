"""Phase 4.2: organizations API."""

import pytest
from django.urls import reverse

from apps.accounts.tests.factories import UserFactory
from apps.escalation.models import EscalationPolicy
from apps.escalation.tests.factories import EscalationPolicyFactory
from apps.incidents.models import Incident
from apps.incidents.tests.factories import IncidentFactory
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.organizations import services
from apps.organizations.models import Membership, Organization
from apps.organizations.serializers import OrganizationSerializer
from apps.schedules.models import Schedule
from apps.schedules.tests.factories import ScheduleFactory
from apps.services.models import Service
from apps.services.tests.factories import ServiceFactory

from .factories import MembershipFactory, OrganizationFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role
LIST = reverse("organization-list")


def detail(org):
    return reverse("organization-detail", kwargs={"org_slug": org.slug})


@pytest.fixture
def user():
    return UserFactory()


@pytest.fixture
def client(api_client, user):
    api_client.force_authenticate(user)
    return api_client


class TestList:
    def test_only_my_orgs_with_my_role(self, client, user):
        mine = MembershipFactory(user=user, role=Role.ADMIN).organization
        # Others in my org, with other roles: must not change my row or my role.
        MembershipFactory(organization=mine, role=Role.OWNER)
        MembershipFactory(organization=mine, role=Role.VIEWER)
        OrganizationFactory()  # not mine
        results = client.get(LIST).json()["results"]
        assert [(o["slug"], o["role"]) for o in results] == [(mine.slug, "admin")]

    def test_query_count(self, client, user, django_assert_num_queries):
        for _ in range(5):
            MembershipFactory(user=user)
        with django_assert_num_queries(1):
            client.get(LIST)


class TestCreate:
    def test_creator_becomes_owner(self, client, user):
        response = client.post(LIST, {"name": "Acme Corp"})
        assert response.status_code == 201
        assert response.json()["slug"] == "acme-corp"
        assert response.json()["role"] == "owner"
        org = Organization.objects.get(slug="acme-corp")
        assert Membership.objects.get(organization=org).user == user
        assert Membership.objects.get(organization=org).role == Role.OWNER

    def test_org_and_membership_are_atomic(self, client, monkeypatch):
        # If the membership INSERT fails, the org INSERT must be undone too.
        def boom(**kwargs):
            raise RuntimeError("membership insert failed")

        monkeypatch.setattr(Membership.objects, "create", boom)
        with pytest.raises(RuntimeError):
            client.post(LIST, {"name": "Acme"})
        assert not Organization.objects.filter(slug="acme").exists()

    def test_duplicate_slug_is_400(self, client):
        OrganizationFactory(slug="acme")
        response = client.post(LIST, {"name": "Acme"})
        assert response.status_code == 400
        assert set(response.json()["error"]["details"]) == {"slug"}

    def test_race_on_slug_is_400_not_500(self, client, monkeypatch, user):
        OrganizationFactory(slug="acme")
        # Simulate the other request winning between our check and INSERT:
        # skip the serializer's check, so only the DB constraint is left.
        monkeypatch.setattr(
            OrganizationSerializer, "validate", lambda self, attrs: attrs
        )
        response = client.post(LIST, {"name": "Acme", "slug": "acme"})
        assert response.status_code == 400
        assert set(response.json()["error"]["details"]) == {"slug"}

    def test_anonymous_is_401(self, api_client):
        assert api_client.post(LIST, {"name": "Acme"}).status_code == 401


class TestDetail:
    @pytest.fixture
    def org(self, user):
        return MembershipFactory(user=user, role=Role.OWNER).organization

    def test_retrieve_includes_my_role(self, client, org):
        body = client.get(detail(org)).json()
        assert (body["slug"], body["role"]) == (org.slug, "owner")

    def test_rename(self, client, org):
        response = client.patch(detail(org), {"name": "New name"})
        assert response.status_code == 200
        org.refresh_from_db()
        assert org.name == "New name"

    def test_slug_cannot_change(self, client, org):
        response = client.patch(detail(org), {"slug": "other"})
        assert response.status_code == 400

    def test_owner_deletes_org_and_everything_in_it(self, client, org):
        # Incident.service is RESTRICT, but RESTRICT allows the delete when
        # the incidents are deleted by the same cascade (ADR 014).
        # Same for Service.escalation_policy and EscalationRule.target_schedule
        # (Phase 6). With PROTECT on either, this delete raised.
        responder = MembershipFactory(organization=org, role=Role.RESPONDER).user
        schedule = ScheduleFactory(organization=org, rotation=[responder])
        policy = EscalationPolicyFactory(
            organization=org, targets=[schedule, responder]
        )
        incident = IncidentFactory(
            service=ServiceFactory(organization=org, escalation_policy=policy)
        )
        notify(incident=incident, user=responder, reason="test", message="m")

        assert client.delete(detail(org)).status_code == 204
        assert not Organization.objects.filter(pk=org.pk).exists()
        assert not Service.objects.filter(organization_id=org.pk).exists()
        assert not Incident.objects.filter(organization_id=org.pk).exists()
        assert not Schedule.objects.filter(pk=schedule.pk).exists()
        assert not EscalationPolicy.objects.filter(pk=policy.pk).exists()
        assert not Notification.objects.exists()


def test_create_organization_service_directly(user):
    org = services.create_organization(name="Acme", slug="acme", owner=user)
    assert org.memberships.get().role == Role.OWNER
