"""Escalation policies over HTTP (6.3): one nested document per policy."""

import pytest
from django.urls import reverse

from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.schedules.tests.factories import ScheduleFactory
from apps.services.tests.factories import ServiceFactory

from .factories import EscalationPolicyFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role


@pytest.fixture
def org():
    return OrganizationFactory()


@pytest.fixture
def alice(org):
    return MembershipFactory(organization=org, role=Role.RESPONDER).user


@pytest.fixture
def admin(api_client, org):
    api_client.force_authenticate(
        MembershipFactory(organization=org, role=Role.ADMIN).user
    )
    return api_client


def list_url(org):
    return reverse("escalation-policy-list", kwargs={"org_slug": org.slug})


def detail_url(policy):
    return reverse(
        "escalation-policy-detail",
        kwargs={"org_slug": policy.organization.slug, "pk": policy.pk},
    )


def errors(response):
    assert response.status_code == 400, response.json()
    return response.json()["error"]["details"]


class TestCreate:
    def test_rules_get_levels_in_order(self, admin, org, alice):
        schedule = ScheduleFactory(organization=org)
        response = admin.post(
            list_url(org),
            {
                "name": "Payments",
                "repeat_count": 2,
                "rules": [
                    {"delay_minutes": 5, "target_user_id": str(alice.pk)},
                    {"delay_minutes": 15, "target_schedule_id": str(schedule.pk)},
                ],
            },
        )
        assert response.status_code == 201, response.json()
        rules = response.json()["rules"]
        assert [r["level"] for r in rules] == [0, 1]
        assert rules[0]["target_user"]["id"] == str(alice.pk)
        assert rules[0]["target_schedule"] is None
        assert rules[1]["target_schedule"] == {
            "id": str(schedule.pk),
            "name": schedule.name,
        }

    @pytest.mark.parametrize("targets", ["both", "neither"])
    def test_exactly_one_target(self, admin, org, alice, targets):
        rule = {"delay_minutes": 5}
        if targets == "both":
            schedule = ScheduleFactory(organization=org)
            rule |= {
                "target_user_id": str(alice.pk),
                "target_schedule_id": str(schedule.pk),
            }
        details = errors(admin.post(list_url(org), {"name": "P", "rules": [rule]}))
        # DRF reports a nested list's errors by item index, failing items
        # only: {"rules": {"0": {...}}} (JSON object keys are strings).
        assert details["rules"]["0"]["non_field_errors"] == [
            "Give exactly one of target_user_id and target_schedule_id."
        ]

    def test_needs_at_least_one_rule(self, admin, org):
        assert "rules" in errors(admin.post(list_url(org), {"name": "P", "rules": []}))

    def test_another_orgs_schedule(self, admin, org):
        rule = {"delay_minutes": 5, "target_schedule_id": str(ScheduleFactory().pk)}
        assert errors(admin.post(list_url(org), {"name": "P", "rules": [rule]}))[
            "rules"
        ] == ["Unknown schedule."]

    def test_viewers_cant_be_paged(self, admin, org):
        viewer = MembershipFactory(organization=org, role=Role.VIEWER).user
        rule = {"delay_minutes": 5, "target_user_id": str(viewer.pk)}
        assert "rules" in errors(
            admin.post(list_url(org), {"name": "P", "rules": [rule]})
        )

    @pytest.mark.parametrize(
        ("change", "field"),
        [({"repeat_count": 10}, "repeat_count"), ({"delay_minutes": 0}, "rules")],
    )
    def test_ranges(self, admin, org, alice, change, field):
        rule = {
            "delay_minutes": change.get("delay_minutes", 5),
            "target_user_id": str(alice.pk),
        }
        body = {
            "name": "P",
            "rules": [rule],
            "repeat_count": change.get("repeat_count", 0),
        }
        assert field in errors(admin.post(list_url(org), body))


class TestUpdate:
    def test_patch_replaces_the_rules(self, admin, org, alice):
        bob = MembershipFactory(organization=org, role=Role.ADMIN).user
        policy = EscalationPolicyFactory(organization=org, targets=[alice, alice])
        response = admin.patch(
            detail_url(policy),
            {"rules": [{"delay_minutes": 30, "target_user_id": str(bob.pk)}]},
        )
        assert response.status_code == 200, response.json()
        assert [r["target_user"]["id"] for r in response.json()["rules"]] == [
            str(bob.pk)
        ]
        assert policy.rules.count() == 1

    def test_patch_name_keeps_the_rules(self, admin, org, alice):
        policy = EscalationPolicyFactory(organization=org, targets=[alice])
        assert len(admin.patch(detail_url(policy), {"name": "N"}).json()["rules"]) == 1

    def test_a_failed_rule_replacement_keeps_the_old_rules(self, admin, org, alice):
        policy = EscalationPolicyFactory(organization=org, targets=[alice])
        bad = [{"delay_minutes": 5, "target_schedule_id": str(ScheduleFactory().pk)}]
        assert admin.patch(detail_url(policy), {"rules": bad}).status_code == 400
        assert policy.rules.count() == 1


class TestListAndDelete:
    def test_query_count(self, admin, org, alice, django_assert_num_queries):
        schedule = ScheduleFactory(organization=org)
        for _ in range(5):
            EscalationPolicyFactory(organization=org, targets=[alice, schedule])
        # membership, policies, rules, their users, their schedules
        with django_assert_num_queries(5):
            response = admin.get(list_url(org))
        assert len(response.json()["results"]) == 5

    def test_delete_a_policy_services_use_is_409(self, admin, org, alice):
        policy = EscalationPolicyFactory(organization=org, targets=[alice])
        ServiceFactory(organization=org, escalation_policy=policy)
        assert admin.delete(detail_url(policy)).status_code == 409

    def test_delete_unused(self, admin, org, alice):
        policy = EscalationPolicyFactory(organization=org, targets=[alice])
        assert admin.delete(detail_url(policy)).status_code == 204


class TestServiceLink:
    def test_service_gets_a_policy(self, admin, org, alice):
        policy = EscalationPolicyFactory(organization=org, targets=[alice])
        service = ServiceFactory(organization=org)
        url = reverse("service-detail", kwargs={"org_slug": org.slug, "pk": service.pk})
        response = admin.patch(url, {"escalation_policy": str(policy.pk)})
        assert response.json()["escalation_policy"] == str(policy.pk)
        assert (
            admin.patch(url, {"escalation_policy": None}).json()["escalation_policy"]
            is None
        )

    def test_another_orgs_policy_is_rejected(self, admin, org):
        service = ServiceFactory(organization=org)
        url = reverse("service-detail", kwargs={"org_slug": org.slug, "pk": service.pk})
        response = admin.patch(
            url, {"escalation_policy": str(EscalationPolicyFactory().pk)}
        )
        assert response.status_code == 400
