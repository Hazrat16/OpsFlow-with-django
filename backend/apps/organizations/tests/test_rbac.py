"""Phase 4.3 + 4.4: the tenant boundary and the RBAC matrix, for EVERY
org-scoped endpoint. A new endpoint gets added to ENDPOINTS, and these
tests then cover it for all four roles and for outsiders.

PLAN.md §3:
| Action                                    | owner | admin | responder | viewer |
| Read org data                             |  ✅   |  ✅   |    ✅     |   ✅   |
| Create / ack / resolve / comment incidents|  ✅   |  ✅   |    ✅     |   ❌   |
| Manage services, schedules, esc. policies |  ✅   |  ✅   |    ❌     |   ❌   |
| Own notification inbox (read, mark read)  |  ✅   |  ✅   |    ✅     |   ✅   |
| Invite / remove members, change roles     |  ✅   |  ✅*  |    ❌     |   ❌   |
| Delete org                                |  ✅   |  ❌   |    ❌     |   ❌   |
"""

from dataclasses import dataclass
from typing import Any

import pytest
from django.urls import reverse

from apps.escalation.tests.factories import EscalationPolicyFactory
from apps.incidents.tests.factories import IncidentFactory
from apps.organizations.models import ROLE_RANK, Membership
from apps.schedules.tests.factories import ScheduleFactory, ScheduleOverrideFactory
from apps.services.tests.factories import ServiceFactory

from .factories import InvitationFactory, MembershipFactory, OrganizationFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role


@dataclass
class World:
    org: Any
    service: Any
    member: Any  # a responder that admin actions are performed on
    invitation: Any
    incident: Any  # #1, triggered, on its own service (so services can be deleted)
    schedule: Any  # with an override; no policy uses it (so it can be deleted)
    override: Any
    policy: Any  # unused by any service (so it can be deleted)


@pytest.fixture
def world():
    org = OrganizationFactory()
    member = MembershipFactory(organization=org, role=Role.RESPONDER)
    return World(
        org=org,
        service=ServiceFactory(organization=org),
        member=member,
        invitation=InvitationFactory(organization=org),
        incident=IncidentFactory(service__organization=org),
        schedule=(schedule := ScheduleFactory(organization=org)),
        override=ScheduleOverrideFactory(schedule=schedule),
        policy=EscalationPolicyFactory(organization=org, targets=[member.user]),
    )


def url(name, w: World, pk=None, **kwargs):
    kwargs["org_slug"] = w.org.slug
    if pk is not None:
        kwargs["pk"] = pk
    return reverse(name, kwargs=kwargs)


def incident_url(name, w: World):
    return url(name, w, number=w.incident.number)


def child_url(name, w: World):
    return url(name, w, incident_number=w.incident.number)


# (id, method, url(world), body, minimum role)
ENDPOINTS = [
    ("org-get", "get", lambda w: url("organization-detail", w), None, Role.VIEWER),
    (
        "org-patch",
        "patch",
        lambda w: url("organization-detail", w),
        {"name": "N"},
        Role.ADMIN,
    ),
    ("org-delete", "delete", lambda w: url("organization-detail", w), None, Role.OWNER),
    ("members-list", "get", lambda w: url("member-list", w), None, Role.VIEWER),
    (
        "member-patch",
        "patch",
        lambda w: url("member-detail", w, w.member.pk),
        {"role": "viewer"},
        Role.ADMIN,
    ),
    (
        "member-remove",
        "delete",
        lambda w: url("member-detail", w, w.member.pk),
        None,
        Role.ADMIN,
    ),
    ("invites-list", "get", lambda w: url("invitation-list", w), None, Role.ADMIN),
    (
        "invite-create",
        "post",
        lambda w: url("invitation-list", w),
        {"email": "new@example.com", "role": "viewer"},
        Role.ADMIN,
    ),
    (
        "invite-revoke",
        "delete",
        lambda w: url("invitation-detail", w, w.invitation.pk),
        None,
        Role.ADMIN,
    ),
    ("services-list", "get", lambda w: url("service-list", w), None, Role.VIEWER),
    (
        "service-get",
        "get",
        lambda w: url("service-detail", w, w.service.pk),
        None,
        Role.VIEWER,
    ),
    (
        "service-create",
        "post",
        lambda w: url("service-list", w),
        {"name": "New"},
        Role.ADMIN,
    ),
    (
        "service-patch",
        "patch",
        lambda w: url("service-detail", w, w.service.pk),
        {"name": "N"},
        Role.ADMIN,
    ),
    (
        "service-delete",
        "delete",
        lambda w: url("service-detail", w, w.service.pk),
        None,
        Role.ADMIN,
    ),
    # -- Phase 5: incidents (read: viewer; act: responder) --
    ("incidents-list", "get", lambda w: url("incident-list", w), None, Role.VIEWER),
    (
        "incident-create",
        "post",
        lambda w: url("incident-list", w),
        lambda w: {"service": str(w.incident.service_id), "title": "T"},
        Role.RESPONDER,
    ),
    (
        "incident-get",
        "get",
        lambda w: incident_url("incident-detail", w),
        None,
        Role.VIEWER,
    ),
    (
        "incident-patch",
        "patch",
        lambda w: incident_url("incident-detail", w),
        {"title": "T2"},
        Role.RESPONDER,
    ),
    (
        "incident-ack",
        "post",
        lambda w: incident_url("incident-acknowledge", w),
        None,
        Role.RESPONDER,
    ),
    (
        "incident-resolve",
        "post",
        lambda w: incident_url("incident-resolve", w),
        None,
        Role.RESPONDER,
    ),
    (
        "incident-assign",
        "post",
        lambda w: incident_url("incident-assign", w),
        {"assignee": None},
        Role.RESPONDER,
    ),
    (
        "comments-list",
        "get",
        lambda w: child_url("incident-comments", w),
        None,
        Role.VIEWER,
    ),
    (
        "comment-create",
        "post",
        lambda w: child_url("incident-comments", w),
        {"body": "hi"},
        Role.RESPONDER,
    ),
    ("timeline", "get", lambda w: child_url("incident-timeline", w), None, Role.VIEWER),
    ("analytics", "get", lambda w: url("analytics-summary", w), None, Role.VIEWER),
    # -- Phase 6: schedules, escalation policies (admin manages), inbox --
    ("schedules-list", "get", lambda w: url("schedule-list", w), None, Role.VIEWER),
    (
        "schedule-get",
        "get",
        lambda w: url("schedule-detail", w, w.schedule.pk),
        None,
        Role.VIEWER,
    ),
    (
        "schedule-on-call",
        "get",
        lambda w: url("schedule-on-call", w, w.schedule.pk),
        None,
        Role.VIEWER,
    ),
    (
        "schedule-create",
        "post",
        lambda w: url("schedule-list", w),
        {"name": "S", "timezone": "UTC", "rotation_start": "2027-01-04"},
        Role.ADMIN,
    ),
    (
        "schedule-patch",
        "patch",
        lambda w: url("schedule-detail", w, w.schedule.pk),
        {"name": "S2"},
        Role.ADMIN,
    ),
    (
        "schedule-delete",
        "delete",
        lambda w: url("schedule-detail", w, w.schedule.pk),
        None,
        Role.ADMIN,
    ),
    (
        "overrides-list",
        "get",
        lambda w: url("schedule-override-list", w, schedule_pk=w.schedule.pk),
        None,
        Role.VIEWER,
    ),
    (
        "override-create",
        "post",
        lambda w: url("schedule-override-list", w, schedule_pk=w.schedule.pk),
        lambda w: {
            "user_id": str(w.member.user_id),
            "start": "2027-01-05T00:00:00Z",
            "end": "2027-01-06T00:00:00Z",
        },
        Role.ADMIN,
    ),
    (
        "override-delete",
        "delete",
        lambda w: url(
            "schedule-override-detail", w, w.override.pk, schedule_pk=w.schedule.pk
        ),
        None,
        Role.ADMIN,
    ),
    (
        "policies-list",
        "get",
        lambda w: url("escalation-policy-list", w),
        None,
        Role.VIEWER,
    ),
    (
        "policy-get",
        "get",
        lambda w: url("escalation-policy-detail", w, w.policy.pk),
        None,
        Role.VIEWER,
    ),
    (
        "policy-create",
        "post",
        lambda w: url("escalation-policy-list", w),
        lambda w: {
            "name": "P",
            "rules": [{"delay_minutes": 5, "target_user_id": str(w.member.user_id)}],
        },
        Role.ADMIN,
    ),
    (
        "policy-patch",
        "patch",
        lambda w: url("escalation-policy-detail", w, w.policy.pk),
        {"name": "P2"},
        Role.ADMIN,
    ),
    (
        "policy-delete",
        "delete",
        lambda w: url("escalation-policy-detail", w, w.policy.pk),
        None,
        Role.ADMIN,
    ),
    ("inbox", "get", lambda w: url("notification-list", w), None, Role.VIEWER),
    (
        "inbox-read-all",
        "post",
        lambda w: url("notification-read-all", w),
        None,
        Role.VIEWER,
    ),
    # -- Phase 7 --
    ("ws-ticket", "post", lambda w: url("ws-ticket", w), None, Role.VIEWER),
]
ENDPOINT_PARAMS = [pytest.param(*e[1:], id=e[0]) for e in ENDPOINTS]


def call(client, method, path, body, w: World):
    if callable(body):  # bodies that need the world's ids
        body = body(w)
    return (
        getattr(client, method)(path, body) if body else getattr(client, method)(path)
    )


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize(("method", "make_url", "body", "minimum"), ENDPOINT_PARAMS)
def test_rbac_matrix(api_client, world, role, method, make_url, body, minimum):
    actor = MembershipFactory(organization=world.org, role=role)
    if role != Role.OWNER:
        MembershipFactory(organization=world.org, role=Role.OWNER)  # an org has one
    api_client.force_authenticate(actor.user)

    response = call(api_client, method, make_url(world), body, world)

    if ROLE_RANK[role] >= ROLE_RANK[minimum]:
        assert 200 <= response.status_code < 300, response.json()
    else:
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "permission_denied"


@pytest.mark.parametrize(("method", "make_url", "body", "minimum"), ENDPOINT_PARAMS)
def test_outsiders_get_404_everywhere(
    api_client, world, method, make_url, body, minimum
):
    # An owner of a *different* org: the most privileged outsider there is.
    outsider = MembershipFactory(role=Role.OWNER)
    api_client.force_authenticate(outsider.user)
    response = call(api_client, method, make_url(world), body, world)
    assert response.status_code == 404
    assert response.json()["error"] == {
        "code": "not_found",
        "message": "Not found.",
        "details": {},
    }


@pytest.mark.parametrize(("method", "make_url", "body", "minimum"), ENDPOINT_PARAMS)
def test_anonymous_gets_401_everywhere(
    api_client, world, method, make_url, body, minimum
):
    assert call(api_client, method, make_url(world), body, world).status_code == 401


@pytest.mark.parametrize(
    "name", ["member-detail", "invitation-detail", "service-detail"]
)
def test_ids_from_another_org_are_404_through_my_org(api_client, name):
    """Object-level isolation: I'm an owner of org A and know an id in org B."""
    mine = MembershipFactory(role=Role.OWNER)
    other_org = OrganizationFactory()
    foreign = {
        "member-detail": lambda: MembershipFactory(organization=other_org),
        "invitation-detail": lambda: InvitationFactory(organization=other_org),
        "service-detail": lambda: ServiceFactory(organization=other_org),
    }[name]()
    api_client.force_authenticate(mine.user)
    path = reverse(name, kwargs={"org_slug": mine.organization.slug, "pk": foreign.pk})
    assert api_client.delete(path).status_code == 404
    assert type(foreign).objects.filter(pk=foreign.pk).exists()
