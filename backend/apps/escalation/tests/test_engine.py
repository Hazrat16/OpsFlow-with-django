"""Step 6.4: the escalation engine.

Most tests call engine.run_step() directly (no Celery) and look at what it
*queued* with transaction.on_commit, without running it. One test runs the
whole chain eagerly. Plan DoD: an acknowledged incident stops escalating,
and running a step twice is harmless.
"""

import threading
from datetime import timedelta

import pytest
from django.core import mail
from django.db import connection
from django.utils import timezone

from apps.escalation import engine
from apps.incidents import services as incidents
from apps.incidents.models import Incident, IncidentEvent
from apps.notifications.models import Notification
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
def bob(org):
    return MembershipFactory(organization=org, role=Role.RESPONDER).user


def service_with(org, *targets, delay=5, repeat_count=0):
    policy = EscalationPolicyFactory(
        organization=org,
        targets=list(targets),
        targets__delay=delay,
        repeat_count=repeat_count,
    )
    return ServiceFactory(organization=org, escalation_policy=policy)


def trigger(service, actor=None):
    return incidents.create_incident(
        organization=service.organization, service=service, title="DB down", actor=actor
    )


def notified(incident):
    """Who got an in-app notification for this incident, in order."""
    rows = Notification.objects.filter(incident=incident, channel="in_app").order_by(
        "created_at"
    )
    return [n.recipient for n in rows]


def escalated_events(incident):
    return list(incident.events.filter(kind=IncidentEvent.Kind.ESCALATED))


# -- starting ----------------------------------------------------------------------


class TestStart:
    def test_trigger_queues_step_0_after_commit(
        self, org, alice, django_capture_on_commit_callbacks
    ):
        service = service_with(org, alice)
        with django_capture_on_commit_callbacks() as callbacks:
            incident = trigger(service)
        assert incident.next_escalation_at is not None
        [queue] = [
            c for c in callbacks if getattr(c, "func", None) == engine.escalate.delay
        ]
        assert queue.args == (str(incident.pk), 0)

    def test_no_policy_no_escalation(self, org, django_capture_on_commit_callbacks):
        with django_capture_on_commit_callbacks() as callbacks:
            incident = trigger(ServiceFactory(organization=org))
        assert incident.next_escalation_at is None
        # (the "triggered" event's live broadcast is queued, nothing else)
        assert not [
            c for c in callbacks if getattr(c, "func", None) == engine.escalate.delay
        ]


# -- one step ------------------------------------------------------------------------


class TestStep:
    def test_notifies_level_0_and_schedules_the_next_step(
        self, org, alice, django_capture_on_commit_callbacks
    ):
        incident = trigger(service_with(org, alice, delay=5))
        before = timezone.now()
        with django_capture_on_commit_callbacks() as callbacks:
            assert engine.run_step(str(incident.pk), 0) == "notified"

        assert notified(incident) == [alice]
        incident.refresh_from_db()
        assert incident.escalation_step == 1
        assert incident.next_escalation_at >= before + timedelta(minutes=5)
        [event] = escalated_events(incident)
        assert event.actor is None
        assert event.data == {
            "step": 0,
            "level": 0,
            "cycle": 0,
            "notified": str(alice.pk),
            "schedule": None,
        }
        # The email waits for the commit too: queued, not sent yet.
        funcs = [c.func for c in callbacks]
        assert funcs.count(engine.escalate.apply_async) == 1
        [next_step] = [c for c in callbacks if c.func == engine.escalate.apply_async]
        assert next_step.keywords == {"args": (str(incident.pk), 1), "countdown": 300}

    def test_schedule_target_pages_whoever_is_on_call(self, org, alice, bob):
        schedule = ScheduleFactory(
            organization=org,
            rotation=[bob, alice],
            rotation_start=timezone.now().date() - timedelta(days=1),
        )
        incident = trigger(service_with(org, schedule))
        engine.run_step(str(incident.pk), 0)
        assert notified(incident) in ([alice], [bob])
        assert escalated_events(incident)[0].data["schedule"] == str(schedule.pk)

    def test_nobody_on_call_still_moves_on(self, org):
        incident = trigger(service_with(org, ScheduleFactory(organization=org)))
        assert engine.run_step(str(incident.pk), 0) == "nobody"
        assert notified(incident) == []
        assert Incident.objects.get(pk=incident.pk).escalation_step == 1

    def test_a_target_who_left_the_org_is_not_paged(self, org, alice):
        incident = trigger(service_with(org, alice))
        Membership.objects.filter(user=alice).delete()
        assert engine.run_step(str(incident.pk), 0) == "nobody"


# -- stopping and idempotency ---------------------------------------------------------


class TestStopsAndRepeats:
    @pytest.mark.parametrize("action", ["acknowledge", "resolve"])
    def test_acknowledged_or_resolved_stops(self, org, alice, action):
        incident = trigger(service_with(org, alice))
        getattr(incidents, f"{action}_incident")(incident=incident, actor=alice)
        assert Incident.objects.get(pk=incident.pk).next_escalation_at is None

        assert engine.run_step(str(incident.pk), 0) == "stopped"
        assert notified(incident) == []

    def test_running_a_step_twice_pages_once(self, org, alice):
        incident = trigger(service_with(org, alice))
        assert engine.run_step(str(incident.pk), 0) == "notified"
        assert engine.run_step(str(incident.pk), 0) == "duplicate"
        assert notified(incident) == [alice]
        assert len(escalated_events(incident)) == 1

    def test_a_step_from_the_future_does_nothing(self, org, alice):
        incident = trigger(service_with(org, alice))
        assert engine.run_step(str(incident.pk), 3) == "duplicate"

    def test_deleted_incident(self, org, alice):
        incident = trigger(service_with(org, alice))
        org.delete()
        assert engine.run_step(str(incident.pk), 0) == "gone"

    def test_policy_removed_from_service_ends_it(self, org, alice):
        incident = trigger(service_with(org, alice))
        incident.service.escalation_policy = None
        incident.service.save()
        assert engine.run_step(str(incident.pk), 0) == "exhausted"
        assert Incident.objects.get(pk=incident.pk).next_escalation_at is None


def test_levels_then_repeats_then_stops(org, alice, bob):
    """2 levels, repeat_count=1: alice, bob, alice, bob, then nothing."""
    incident = trigger(service_with(org, alice, bob, repeat_count=1))
    results = [engine.run_step(str(incident.pk), step) for step in range(5)]
    assert results == ["notified"] * 4 + ["exhausted"]
    assert notified(incident) == [alice, bob, alice, bob]
    assert [e.data["cycle"] for e in escalated_events(incident)] == [0, 0, 1, 1]
    assert Incident.objects.get(pk=incident.pk).next_escalation_at is None


def test_whole_chain_through_celery_eagerly(
    org, alice, bob, django_capture_on_commit_callbacks
):
    """End to end, through the real tasks (eager mode: countdowns ignored,
    each queued step runs at once). Proves the pieces are wired together:
    trigger → step 0 → step 1 → step 2 (exhausted), emails sent."""
    with django_capture_on_commit_callbacks(execute=True):
        incident = trigger(service_with(org, alice, bob))
    assert notified(incident) == [alice, bob]
    assert sorted(m.to[0] for m in mail.outbox) == sorted([alice.email, bob.email])
    assert Incident.objects.get(pk=incident.pk).next_escalation_at is None


# -- the overdue sweep -------------------------------------------------------------------


def test_sweep_requeues_only_overdue_triggered_incidents(org, alice, monkeypatch):
    queued = []
    monkeypatch.setattr(engine.escalate, "delay", lambda *args: queued.append(args))
    service = service_with(org, alice)
    overdue = trigger(service)
    Incident.objects.filter(pk=overdue.pk).update(
        escalation_step=2, next_escalation_at=timezone.now() - timedelta(minutes=10)
    )
    trigger(service)  # due now: inside the grace period, not overdue
    acked = trigger(service)
    incidents.acknowledge_incident(incident=acked, actor=alice)

    assert engine.resume_overdue_escalations() == 1
    assert queued == [(str(overdue.pk), 2)]


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicate_steps_page_once(monkeypatch):
    """Two workers get the same step at once (a redelivery racing the
    original). The row lock serialises them; the second sees the advanced
    step and backs off."""
    # Without a test transaction, on_commit fires for real, and eager Celery
    # would run the whole chain during trigger(). Queue nothing instead.
    monkeypatch.setattr(engine.escalate, "delay", lambda *a: None)
    monkeypatch.setattr(engine.escalate, "apply_async", lambda *a, **k: None)
    org = OrganizationFactory()
    alice = MembershipFactory(organization=org, role=Role.RESPONDER).user
    incident = trigger(service_with(org, alice))
    start = threading.Barrier(2)
    results = []

    def run():
        try:
            start.wait()
            results.append(engine.run_step(str(incident.pk), 0))
        finally:
            connection.close()

    threads = [threading.Thread(target=run) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == ["duplicate", "notified"]
    assert Notification.objects.filter(incident=incident).count() == 2  # in-app + email
