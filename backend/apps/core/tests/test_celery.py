"""Steps 6.1 + 6.6: Celery wiring, the beat schedule, housekeeping tasks,
and one test against a real worker and a real Redis broker."""

import os
import time
from datetime import timedelta

import pytest
from celery.contrib.testing.worker import start_worker
from celery.schedules import crontab
from django.conf import settings
from django.core import mail
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.tasks import flush_expired_tokens
from apps.accounts.tests.factories import UserFactory
from apps.core.request_id import get_request_id, reset_request_id, set_request_id
from apps.escalation.models import MAX_DELAY_MINUTES
from apps.incidents.tests.factories import IncidentFactory
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.notifications.tasks import purge_old_notifications
from apps.organizations.models import Invitation
from apps.organizations.tasks import delete_expired_invitations, send_invitation_email
from apps.organizations.tests.factories import InvitationFactory, MembershipFactory
from config.celery import app

seen_request_ids = []


@app.task(name="tests.record_request_id")
def record_request_id():
    seen_request_ids.append(get_request_id())


pytestmark = pytest.mark.django_db


class TestConfiguration:
    def test_reliability_settings(self):
        assert app.conf.task_acks_late is True
        assert app.conf.worker_prefetch_multiplier == 1
        assert app.conf.task_ignore_result is True

    def test_worker_keeps_django_logging(self):
        # JSON lines with request ids, not Celery's own format (Step 8.5)
        assert app.conf.worker_hijack_root_logger is False

    def test_visibility_timeout_outlasts_the_longest_escalation_delay(self):
        timeout = app.conf.broker_transport_options["visibility_timeout"]
        assert timeout > MAX_DELAY_MINUTES * 60

    def test_tasks_are_discovered(self):
        app.loader.import_default_modules()
        for name in [
            "apps.organizations.tasks.send_invitation_email",
            "apps.notifications.tasks.send_email_notification",
            "apps.escalation.engine.escalate",
        ]:
            assert name in app.tasks


class TestBeatSchedule:
    def test_every_entry_names_a_registered_task(self):
        app.loader.import_default_modules()
        for name, entry in settings.CELERY_BEAT_SCHEDULE.items():
            assert entry["task"] in app.tasks, name

    def test_when(self):
        schedule = settings.CELERY_BEAT_SCHEDULE
        assert schedule["resume-overdue-escalations"]["schedule"] == 60.0
        nightly = schedule["delete-expired-invitations"]["schedule"]
        assert isinstance(nightly, crontab)
        assert nightly.hour == {3} and nightly.minute == {0}


class TestInvitationEmailTask:
    def test_sends(self):
        invitation = InvitationFactory()
        assert send_invitation_email(str(invitation.pk), "tok") == "sent"
        assert "#token=tok" in mail.outbox[0].body

    def test_revoked_before_the_worker_ran(self):
        invitation = InvitationFactory()
        invitation_id = str(invitation.pk)
        invitation.delete()
        assert send_invitation_email(invitation_id, "tok") == "skipped"
        assert mail.outbox == []

    def test_already_accepted(self):
        invitation = InvitationFactory(accepted_at=timezone.now())
        assert send_invitation_email(str(invitation.pk), "tok") == "skipped"


class TestHousekeeping:
    def test_delete_expired_invitations(self):
        now = timezone.now()
        expired = InvitationFactory(expires_at=now - timedelta(minutes=1))
        live = InvitationFactory()
        accepted = InvitationFactory(
            expires_at=now - timedelta(days=1), accepted_at=now
        )
        assert delete_expired_invitations() == 1
        remaining = set(Invitation.objects.values_list("pk", flat=True))
        assert remaining == {live.pk, accepted.pk}
        assert expired.pk not in remaining

    def test_purge_old_notifications(self):
        member = MembershipFactory()
        incident = IncidentFactory(service__organization=member.organization)
        notify(incident=incident, user=member.user, reason="old", message="m")
        notify(incident=incident, user=member.user, reason="new", message="m")
        Notification.objects.filter(idempotency_key__startswith="old").update(
            created_at=timezone.now() - timedelta(days=91)
        )
        assert purge_old_notifications() == 2  # in-app + email
        assert Notification.objects.count() == 2

    def test_flush_expired_tokens(self):
        user = UserFactory()
        RefreshToken.for_user(user)  # recorded as outstanding
        RefreshToken.for_user(user)
        OutstandingToken.objects.filter(pk=OutstandingToken.objects.first().pk).update(
            expires_at=timezone.now() - timedelta(seconds=1)
        )
        assert flush_expired_tokens() == 1
        assert OutstandingToken.objects.count() == 1


# -- a real worker -------------------------------------------------------------------


def redis_is_up() -> bool:
    try:
        with app.connection_for_write() as conn:
            conn.ensure_connection(max_retries=1, timeout=1)
        return True
    except Exception:  # noqa: BLE001 - any failure means "no broker"
        return False


@pytest.fixture
def real_worker():
    """A worker thread consuming from Redis, as in production, but on a
    test-only queue so it never takes (or leaves) messages for a dev worker
    on the same Redis. One queue per xdist process: with a shared queue, two
    of these tests running in parallel took each other's tasks, and the email
    landed in the other process's outbox (a flaky failure)."""
    if not redis_is_up():
        pytest.skip("Redis isn't running (docker compose up -d redis)")
    queue = f"opsflow-test-{os.environ.get('PYTEST_XDIST_WORKER', 'main')}"
    app.conf.update(task_always_eager=False, task_default_queue=queue)
    try:
        with start_worker(app, queues=[queue], perform_ping_check=False, pool="solo"):
            yield
    finally:
        app.conf.update(task_always_eager=True, task_default_queue="celery")


@pytest.mark.django_db(transaction=True)  # the worker thread must see committed rows
def test_task_runs_in_a_real_worker(real_worker):
    invitation = InvitationFactory()
    send_invitation_email.delay(str(invitation.pk), "real-worker-token")
    deadline = time.monotonic() + 10
    while not mail.outbox and time.monotonic() < deadline:
        time.sleep(0.05)
    assert len(mail.outbox) == 1
    assert "real-worker-token" in mail.outbox[0].body


@pytest.mark.django_db(transaction=True)
def test_request_id_crosses_the_broker(real_worker):
    """Step 8.5: the id of the HTTP request that queued a task shows up in
    the worker's logs, through a message header."""
    seen_request_ids.clear()
    token = set_request_id("req-through-redis")
    try:
        record_request_id.delay()
    finally:
        reset_request_id(token)
    deadline = time.monotonic() + 10
    while not seen_request_ids and time.monotonic() < deadline:
        time.sleep(0.05)
    assert seen_request_ids == ["req-through-redis"]
