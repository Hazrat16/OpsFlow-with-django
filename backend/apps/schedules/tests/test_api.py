"""Schedules, rotations and overrides over HTTP (6.2). Roles: test_rbac.py."""

from datetime import UTC, date, datetime

import pytest
from django.urls import reverse

from apps.escalation.models import EscalationPolicy, EscalationRule
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory

from .factories import ScheduleFactory, ScheduleOverrideFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role


@pytest.fixture
def org():
    return OrganizationFactory()


@pytest.fixture
def people(org):
    return [
        MembershipFactory(organization=org, role=Role.RESPONDER).user for _ in range(3)
    ]


@pytest.fixture
def admin(api_client, org):
    api_client.force_authenticate(
        MembershipFactory(organization=org, role=Role.ADMIN).user
    )
    return api_client


def list_url(org):
    return reverse("schedule-list", kwargs={"org_slug": org.slug})


def detail_url(schedule, name="schedule-detail"):
    return reverse(
        name, kwargs={"org_slug": schedule.organization.slug, "pk": schedule.pk}
    )


def overrides_url(schedule, pk=None):
    kwargs = {"org_slug": schedule.organization.slug, "schedule_pk": schedule.pk}
    if pk:
        return reverse("schedule-override-detail", kwargs={**kwargs, "pk": pk})
    return reverse("schedule-override-list", kwargs=kwargs)


def ids(users):
    return [str(u.pk) for u in users]


BODY = {
    "name": "Primary",
    "timezone": "Europe/Berlin",
    "rotation_start": "2027-01-04",
    "handoff_time": "09:00",
    "shift_days": 7,
}


class TestCreateAndEdit:
    def test_create_with_rotation_in_order(self, admin, org, people):
        order = [people[2], people[0], people[1]]
        response = admin.post(list_url(org), {**BODY, "rotation_user_ids": ids(order)})
        assert response.status_code == 201, response.json()
        assert [u["id"] for u in response.json()["rotation"]] == ids(order)
        assert "rotation_user_ids" not in response.json()

    def test_patch_replaces_the_rotation(self, admin, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        response = admin.patch(
            detail_url(schedule), {"rotation_user_ids": ids(people[:1])}
        )
        assert [u["id"] for u in response.json()["rotation"]] == ids(people[:1])
        assert schedule.rotation.count() == 1

    def test_patch_without_rotation_keeps_it(self, admin, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        response = admin.patch(detail_url(schedule), {"name": "Renamed"})
        assert len(response.json()["rotation"]) == 3

    @pytest.mark.parametrize(
        ("change", "field"),
        [
            ({"timezone": "Mars/Olympus"}, "timezone"),
            ({"timezone": "posix/UTC"}, "timezone"),
            ({"shift_days": 0}, "shift_days"),
            ({"rotation_start": "soon"}, "rotation_start"),
        ],
    )
    def test_invalid_fields(self, admin, org, change, field):
        response = admin.post(list_url(org), {**BODY, **change})
        assert response.status_code == 400
        assert field in response.json()["error"]["details"]

    def test_rotation_ids_must_be_unique(self, admin, org, people):
        response = admin.post(
            list_url(org), {**BODY, "rotation_user_ids": ids([people[0], people[0]])}
        )
        assert response.status_code == 400

    @pytest.mark.parametrize("who", ["viewer", "outsider"])
    def test_rotation_is_responders_of_this_org(self, admin, org, people, who):
        stranger = {
            "viewer": lambda: (
                MembershipFactory(organization=org, role=Role.VIEWER).user
            ),
            "outsider": lambda: MembershipFactory(role=Role.OWNER).user,
        }[who]()
        response = admin.post(
            list_url(org), {**BODY, "rotation_user_ids": ids([people[0], stranger])}
        )
        assert response.status_code == 400
        assert response.json()["error"]["details"]["rotation_user_ids"] == [
            "Must be a responder, admin or owner of this organization."
        ]

    def test_delete_a_schedule_a_policy_uses_is_409(self, admin, org, people):
        schedule = ScheduleFactory(organization=org)
        policy = EscalationPolicy.objects.create(organization=org, name="P")
        EscalationRule.objects.create(
            policy=policy, level=0, delay_minutes=5, target_schedule=schedule
        )
        response = admin.delete(detail_url(schedule))
        assert response.status_code == 409
        assert (
            response.json()["error"]["message"]
            == "An escalation policy uses this schedule."
        )


class TestList:
    def test_query_count_does_not_grow(
        self, admin, org, people, django_assert_num_queries
    ):
        for _ in range(5):
            ScheduleFactory(organization=org, rotation=people)
        # membership, schedules, rotations (+ users) for the whole page
        with django_assert_num_queries(3):
            response = admin.get(list_url(org))
        assert len(response.json()["results"]) == 5

    def test_rotation_hides_people_who_left(self, admin, org, people):
        ScheduleFactory(organization=org, rotation=people)
        Membership.objects.filter(user=people[0]).delete()
        [row] = admin.get(list_url(org)).json()["results"]
        assert [u["id"] for u in row["rotation"]] == ids(people[1:])


class TestOnCall:
    def test_at_a_given_time(self, admin, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        url = detail_url(schedule, "schedule-on-call") + "?at=2027-01-12T10:00:00Z"
        body = admin.get(url).json()
        assert body["user"]["id"] == str(people[1].pk)
        assert body["source"] == "rotation"
        assert body["start"] == "2027-01-11T09:00:00Z"
        assert body["end"] == "2027-01-18T09:00:00Z"

    def test_defaults_to_now(self, admin, org, people):
        schedule = ScheduleFactory(
            organization=org, rotation=people, rotation_start=date(2020, 1, 6)
        )
        assert (
            admin.get(detail_url(schedule, "schedule-on-call")).json()["user"]
            is not None
        )

    def test_nobody(self, admin, org):
        schedule = ScheduleFactory(organization=org)
        body = admin.get(detail_url(schedule, "schedule-on-call")).json()
        assert (body["user"], body["source"]) == (None, "none")

    def test_bad_at(self, admin, org):
        schedule = ScheduleFactory(organization=org)
        response = admin.get(detail_url(schedule, "schedule-on-call") + "?at=noon")
        assert response.status_code == 400


class TestOverrides:
    def test_create_list_delete(self, admin, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        created = admin.post(
            overrides_url(schedule),
            {
                "user_id": str(people[2].pk),
                "start": "2027-01-05T00:00:00Z",
                "end": "2027-01-06T00:00:00Z",
            },
        )
        assert created.status_code == 201, created.json()
        assert created.json()["user"]["id"] == str(people[2].pk)

        on_call = admin.get(
            detail_url(schedule, "schedule-on-call") + "?at=2027-01-05T12:00:00Z"
        )
        assert on_call.json()["source"] == "override"

        [row] = admin.get(overrides_url(schedule)).json()["results"]
        assert admin.delete(overrides_url(schedule, row["id"])).status_code == 204
        assert not schedule.overrides.exists()

    def test_end_after_start(self, admin, org, people):
        schedule = ScheduleFactory(organization=org)
        response = admin.post(
            overrides_url(schedule),
            {
                "user_id": str(people[0].pk),
                "start": "2027-01-06T00:00:00Z",
                "end": "2027-01-06T00:00:00Z",
            },
        )
        assert response.status_code == 400
        assert "end" in response.json()["error"]["details"]

    def test_user_must_be_a_responder_here(self, admin, org):
        schedule = ScheduleFactory(organization=org)
        response = admin.post(
            overrides_url(schedule),
            {
                "user_id": str(MembershipFactory().user_id),
                "start": "2027-01-05T00:00:00Z",
                "end": "2027-01-06T00:00:00Z",
            },
        )
        assert response.status_code == 400

    def test_another_orgs_schedule_is_404(self, admin, org):
        foreign = ScheduleFactory()
        ScheduleOverrideFactory(schedule=foreign)
        url = reverse(
            "schedule-override-list",
            kwargs={"org_slug": org.slug, "schedule_pk": foreign.pk},
        )
        assert admin.get(url).status_code == 404

    def test_another_schedules_override_is_404(self, admin, org):
        mine, other = (
            ScheduleFactory(organization=org),
            ScheduleFactory(organization=org),
        )
        override = ScheduleOverrideFactory(
            schedule=other,
            start=datetime(2027, 1, 1, tzinfo=UTC),
            end=datetime(2027, 1, 2, tzinfo=UTC),
        )
        assert admin.delete(overrides_url(mine, override.pk)).status_code == 404
        assert other.overrides.exists()
