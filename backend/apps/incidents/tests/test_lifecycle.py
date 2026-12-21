"""Steps 5.2 + 5.3: the state machine and its timeline, at the service layer.

The expected table below is written out by hand, not imported from
services.TRANSITIONS: a test that reads the table it checks would agree
with any bug in it.
"""

import threading

import pytest
from django.db import connection
from rest_framework.exceptions import ValidationError

from apps.core.exceptions import Conflict
from apps.incidents import services
from apps.incidents.models import Comment, Incident, IncidentEvent
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from apps.services.tests.factories import ServiceFactory

pytestmark = pytest.mark.django_db
Status = Incident.Status
Kind = IncidentEvent.Kind
Role = Membership.Role

ACTIONS = {
    "acknowledge": services.acknowledge_incident,
    "resolve": services.resolve_incident,
}
# (from, action) → to. Every pair not listed must be a 409.
ALLOWED = {
    (Status.TRIGGERED, "acknowledge"): Status.ACKNOWLEDGED,
    (Status.TRIGGERED, "resolve"): Status.RESOLVED,
    (Status.ACKNOWLEDGED, "resolve"): Status.RESOLVED,
}


def incident_in(status, incident, actor):
    """Walk a fresh incident to `status` through the real transitions."""
    if status == Status.ACKNOWLEDGED:
        incident = services.acknowledge_incident(incident=incident, actor=actor)
    if status == Status.RESOLVED:
        incident = services.resolve_incident(incident=incident, actor=actor)
    return incident


def kinds(incident):
    return list(incident.events.values_list("kind", flat=True))


# -- create ----------------------------------------------------------------------


class TestCreate:
    def test_writes_one_triggered_event(self, incident, responder):
        assert incident.status == Status.TRIGGERED
        assert incident.created_by == responder
        [event] = incident.events.all()
        assert event.kind == Kind.TRIGGERED
        assert event.actor == responder
        assert event.data == {"severity": "sev3", "assignee": None}

    def test_with_an_assignee(self, service, responder):
        incident = services.create_incident(
            organization=service.organization,
            service=service,
            title="x",
            actor=responder,
            assignee_id=responder.pk,
        )
        assert incident.assignee == responder
        assert incident.events.get().data["assignee"] == str(responder.pk)

    def test_inactive_service_is_rejected(self, service, responder):
        service.is_active = False
        service.save()
        with pytest.raises(ValidationError) as exc:
            services.create_incident(
                organization=service.organization,
                service=service,
                title="x",
                actor=responder,
            )
        assert "service" in exc.value.detail

    def test_service_from_another_org_is_rejected(self, org, responder):
        with pytest.raises(ValidationError):
            services.create_incident(
                organization=org, service=ServiceFactory(), title="x", actor=responder
            )
        assert not Incident.objects.exists()


# -- the transition table (5.2) --------------------------------------------------


@pytest.mark.parametrize("action", list(ACTIONS))
@pytest.mark.parametrize("start", list(Status))
def test_transition_table(incident, responder, start, action):
    incident = incident_in(start, incident, responder)
    before = Incident.objects.get(pk=incident.pk)
    events_before = kinds(incident)

    if (start, action) in ALLOWED:
        result = ACTIONS[action](incident=incident, actor=responder)
        target = ALLOWED[(start, action)]
        stored = Incident.objects.get(pk=incident.pk)
        assert result.status == stored.status == target
        if target == Status.ACKNOWLEDGED:
            assert stored.acknowledged_at is not None
        if target == Status.RESOLVED:
            assert stored.resolved_at is not None
            # resolving keeps the ack time (MTTA needs it)
            assert stored.acknowledged_at == before.acknowledged_at
        # exactly one new event, describing this transition
        new = list(incident.events.all())[len(events_before) :]
        assert [(e.kind, e.actor, e.data) for e in new] == [
            (target, responder, {"from": start})
        ]
    else:
        with pytest.raises(Conflict) as exc:
            ACTIONS[action](incident=incident, actor=responder)
        assert exc.value.detail.code == "invalid_transition"
        stored = Incident.objects.get(pk=incident.pk)
        assert (stored.status, stored.acknowledged_at, stored.resolved_at) == (
            before.status,
            before.acknowledged_at,
            before.resolved_at,
        )
        assert kinds(incident) == events_before


def test_decisions_use_the_database_state_not_the_callers_copy(incident, responder):
    # Someone else acknowledged it after we loaded it: our copy still says
    # "triggered". The service re-reads under a lock, so this is a 409,
    # not a second acknowledgement.
    stale = Incident.objects.get(pk=incident.pk)
    services.acknowledge_incident(incident=incident, actor=responder)
    with pytest.raises(Conflict):
        services.acknowledge_incident(incident=stale, actor=responder)
    assert kinds(incident).count(Kind.ACKNOWLEDGED) == 1


def test_transition_and_event_are_one_transaction(incident, responder, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("event write failed")

    monkeypatch.setattr(services, "_record", boom)
    with pytest.raises(RuntimeError):
        services.acknowledge_incident(incident=incident, actor=responder)
    # The status change was rolled back with the failed event write.
    assert Incident.objects.get(pk=incident.pk).status == Status.TRIGGERED


@pytest.mark.django_db(transaction=True)
def test_concurrent_acknowledgements_one_wins(service):
    """Two responders press "acknowledge" at the same moment. Without the
    row lock both read "triggered" and both succeed: two events, and the
    second overwrites acknowledged_at."""
    org = service.organization
    a = MembershipFactory(organization=org, role=Role.RESPONDER).user
    b = MembershipFactory(organization=org, role=Role.RESPONDER).user
    incident = services.create_incident(
        organization=org, service=service, title="x", actor=a
    )
    start = threading.Barrier(2)
    results = []

    def ack(actor):
        try:
            start.wait()
            services.acknowledge_incident(incident=incident, actor=actor)
            results.append("ok")
        except Conflict:
            results.append("conflict")
        finally:
            connection.close()

    threads = [threading.Thread(target=ack, args=(u,)) for u in (a, b)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == ["conflict", "ok"]
    assert incident.events.filter(kind=Kind.ACKNOWLEDGED).count() == 1


# -- assign ----------------------------------------------------------------------


class TestAssign:
    def test_assign_and_unassign(self, incident, responder):
        services.assign_incident(
            incident=incident, assignee_id=responder.pk, actor=responder
        )
        services.assign_incident(incident=incident, assignee_id=None, actor=responder)

        assert Incident.objects.get(pk=incident.pk).assignee is None
        assigned = incident.events.filter(kind=Kind.ASSIGNED)
        assert [e.data for e in assigned] == [
            {"from": None, "to": str(responder.pk)},
            {"from": str(responder.pk), "to": None},
        ]

    def test_same_assignee_again_is_a_no_op(self, incident, responder):
        services.assign_incident(
            incident=incident, assignee_id=responder.pk, actor=responder
        )
        services.assign_incident(
            incident=incident, assignee_id=responder.pk, actor=responder
        )
        assert incident.events.filter(kind=Kind.ASSIGNED).count() == 1

    @pytest.mark.parametrize("who", ["viewer", "outsider", "unknown"])
    def test_only_responders_and_up_in_this_org(self, incident, responder, who):
        import uuid

        user_id = {
            "viewer": lambda: (
                MembershipFactory(
                    organization=incident.organization, role=Role.VIEWER
                ).user_id
            ),
            "outsider": lambda: MembershipFactory(role=Role.OWNER).user_id,
            "unknown": uuid.uuid4,
        }[who]()
        with pytest.raises(ValidationError) as exc:
            services.assign_incident(
                incident=incident, assignee_id=user_id, actor=responder
            )
        # The same message whether or not the account exists.
        assert str(exc.value.detail["assignee"]) == (
            "Must be a responder, admin or owner of this organization."
        )

    def test_resolved_incidents_cant_be_reassigned(self, incident, responder):
        incident = incident_in(Status.RESOLVED, incident, responder)
        with pytest.raises(Conflict):
            services.assign_incident(
                incident=incident, assignee_id=responder.pk, actor=responder
            )


# -- update ----------------------------------------------------------------------


class TestUpdate:
    def test_one_event_lists_what_changed(self, incident, responder):
        services.update_incident(
            incident=incident, actor=responder, title="DB down", severity="sev1"
        )
        event = incident.events.get(kind=Kind.UPDATED)
        # title was already "DB down": not listed
        assert event.data == {"changes": {"severity": {"from": "sev3", "to": "sev1"}}}

    def test_no_change_no_event(self, incident, responder):
        services.update_incident(incident=incident, actor=responder, title="DB down")
        assert not incident.events.filter(kind=Kind.UPDATED).exists()

    def test_status_is_not_editable(self, incident, responder):
        with pytest.raises(TypeError):
            services.update_incident(
                incident=incident, actor=responder, status="resolved"
            )


# -- comments --------------------------------------------------------------------


def test_comment_writes_a_commented_event(incident, responder):
    comment = services.add_comment(incident=incident, author=responder, body="Looking")
    event = incident.events.get(kind=Kind.COMMENTED)
    assert event.data == {"comment": str(comment.pk)}
    assert event.actor == responder
    assert Comment.objects.get().body == "Looking"


def test_every_kind_of_change_writes_exactly_one_event(incident, responder):
    """The 5.3 DoD, end to end: the timeline reads like the story."""
    services.update_incident(incident=incident, actor=responder, severity="sev1")
    services.assign_incident(
        incident=incident, assignee_id=responder.pk, actor=responder
    )
    services.acknowledge_incident(incident=incident, actor=responder)
    services.add_comment(incident=incident, author=responder, body="Rolled back")
    services.resolve_incident(incident=incident, actor=responder)
    assert kinds(incident) == [
        Kind.TRIGGERED,
        Kind.UPDATED,
        Kind.ASSIGNED,
        Kind.ACKNOWLEDGED,
        Kind.COMMENTED,
        Kind.RESOLVED,
    ]
