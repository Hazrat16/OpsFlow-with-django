"""Admin pages for the Phase 6 models load, and the notification log is
read-only."""

import pytest
from django.urls import reverse

from apps.incidents.tests.factories import IncidentFactory
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.organizations.tests.factories import MembershipFactory
from apps.schedules.tests.factories import ScheduleFactory, ScheduleOverrideFactory

from .factories import EscalationPolicyFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def objects():
    member = MembershipFactory()
    schedule = ScheduleFactory(organization=member.organization, rotation=[member.user])
    incident = IncidentFactory(service__organization=member.organization)
    notify(incident=incident, user=member.user, reason="r", message="m")
    return {
        "schedules_schedule": schedule,
        "schedules_scheduleoverride": ScheduleOverrideFactory(
            schedule=schedule, user=member.user
        ),
        "escalation_escalationpolicy": EscalationPolicyFactory(
            organization=member.organization, targets=[member.user, schedule]
        ),
        "notifications_notification": Notification.objects.first(),
    }


@pytest.mark.parametrize(
    "model",
    [
        "schedules_schedule",
        "schedules_scheduleoverride",
        "escalation_escalationpolicy",
        "notifications_notification",
    ],
)
def test_changelist_and_change_pages_load(admin_client, objects, model):
    assert admin_client.get(reverse(f"admin:{model}_changelist")).status_code == 200
    change = reverse(f"admin:{model}_change", args=[objects[model].pk])
    assert admin_client.get(change).status_code == 200


def test_notifications_cant_be_added_or_edited(admin_client, objects):
    assert (
        admin_client.get(reverse("admin:notifications_notification_add")).status_code
        == 403
    )
    change = reverse(
        "admin:notifications_notification_change",
        args=[objects["notifications_notification"].pk],
    )
    response = admin_client.post(change, {"message": "forged"})
    assert response.status_code == 403
