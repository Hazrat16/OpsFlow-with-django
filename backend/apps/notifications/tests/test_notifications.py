"""Step 6.5: notifications. DoD: a duplicate task run sends one notification."""

from smtplib import SMTPException

import pytest
from django.core import mail
from django.urls import reverse

from apps.incidents.tests.factories import IncidentFactory
from apps.notifications import tasks
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from config.celery import app as celery_app

pytestmark = pytest.mark.django_db
Status = Notification.Status


@pytest.fixture
def member():
    return MembershipFactory(role=Membership.Role.RESPONDER)


@pytest.fixture
def incident(member):
    return IncidentFactory(service__organization=member.organization, title="DB down")


def page(incident, user, reason="escalation:x:0"):
    return notify(
        incident=incident,
        user=user,
        reason=reason,
        message=f"#{incident.number} DB down",
    )


class TestNotify:
    def test_one_row_per_channel(self, incident, member):
        in_app, email = sorted(
            page(incident, member.user), key=lambda n: n.channel != "in_app"
        )
        assert (in_app.channel, in_app.status) == ("in_app", Status.SENT)
        assert (email.channel, email.status) == ("email", Status.PENDING)

    def test_same_reason_twice_is_one_notification(self, incident, member):
        page(incident, member.user)
        page(incident, member.user)
        assert Notification.objects.count() == 2  # in-app + email, once

    def test_email_is_queued_after_commit(
        self, incident, member, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=False) as callbacks:
            page(incident, member.user)
        assert mail.outbox == []  # nothing sent inside the transaction
        assert [c.func for c in callbacks] == [tasks.send_email_notification.delay]

    def test_repeat_call_queues_no_second_email(
        self, incident, member, django_capture_on_commit_callbacks
    ):
        page(incident, member.user)
        with django_capture_on_commit_callbacks() as callbacks:
            page(incident, member.user)
        assert callbacks == []


@pytest.fixture
def celery_handles_retries():
    """Eager mode normally re-raises everything a task raises, including
    the Retry that self.retry() uses to ask for another attempt. Turned off
    here, Celery handles a Retry as a worker would: it runs the task again."""
    celery_app.conf.task_eager_propagates = False
    yield
    celery_app.conf.task_eager_propagates = True


class TestEmailTask:
    def email_row(self, incident, member):
        page(incident, member.user)
        return Notification.objects.get(channel="email")

    def test_sends_and_marks_sent(self, incident, member):
        row = self.email_row(incident, member)
        assert tasks.send_email_notification(str(row.pk)) == "sent"
        row.refresh_from_db()
        assert row.status == Status.SENT and row.sent_at is not None
        [message] = mail.outbox
        assert message.to == [member.user.email]
        assert (
            f"/orgs/{incident.organization.slug}/incidents/{incident.number}"
            in message.body
        )

    def test_duplicate_run_sends_once(self, incident, member):
        row = self.email_row(incident, member)
        tasks.send_email_notification(str(row.pk))
        assert tasks.send_email_notification(str(row.pk)) == "skipped"
        assert len(mail.outbox) == 1

    def test_retries_with_backoff_then_succeeds(
        self, incident, member, monkeypatch, celery_handles_retries
    ):
        row = self.email_row(incident, member)
        calls = []
        real_send = tasks.send_mail

        def flaky(**kwargs):
            calls.append(1)
            if len(calls) < 3:
                raise SMTPException("try later")
            return real_send(**kwargs)

        monkeypatch.setattr(tasks, "send_mail", flaky)
        # .apply() runs it like a worker would; in eager mode a retry runs
        # again at once (the countdown is ignored).
        tasks.send_email_notification.apply(args=(str(row.pk),))
        row.refresh_from_db()
        assert (len(calls), row.status) == (3, Status.SENT)

    def test_gives_up_after_max_retries(
        self, incident, member, monkeypatch, celery_handles_retries
    ):
        row = self.email_row(incident, member)
        calls = []

        def down(**kwargs):
            calls.append(1)
            raise ConnectionRefusedError("smtp down")

        monkeypatch.setattr(tasks, "send_mail", down)
        tasks.send_email_notification.apply(args=(str(row.pk),))
        row.refresh_from_db()
        assert (len(calls), row.status) == (tasks.MAX_RETRIES + 1, Status.FAILED)

    def test_backoff_doubles(self, incident, member, monkeypatch):
        row = self.email_row(incident, member)
        countdowns = []

        def record_retry(*, exc, countdown):
            countdowns.append(countdown)
            raise exc

        monkeypatch.setattr(tasks, "send_mail", _raise)
        monkeypatch.setattr(tasks.send_email_notification, "retry", record_retry)
        for retries in range(3):  # what the worker tells the task on each attempt
            tasks.send_email_notification.push_request(retries=retries)
            try:
                with pytest.raises(SMTPException):
                    tasks.send_email_notification.run(str(row.pk))
            finally:
                tasks.send_email_notification.pop_request()
        assert countdowns == [30, 60, 120]


def _raise(**kwargs):
    raise SMTPException("down")


# -- inbox API -------------------------------------------------------------------


def inbox_url(org, name="notification-list", **kwargs):
    return reverse(name, kwargs={"org_slug": org.slug, **kwargs})


class TestInbox:
    @pytest.fixture
    def client(self, api_client, member):
        api_client.force_authenticate(member.user)
        return api_client

    def test_only_my_in_app_notifications_in_this_org(self, client, incident, member):
        page(incident, member.user)
        other = MembershipFactory(organization=member.organization)
        page(incident, other.user, reason="other")
        mine_elsewhere = MembershipFactory(user=member.user)
        page(
            IncidentFactory(service__organization=mine_elsewhere.organization),
            member.user,
        )

        [row] = client.get(inbox_url(member.organization)).json()["results"]
        assert row["incident"] == {
            "number": incident.number,
            "title": "DB down",
            "status": "triggered",
        }
        assert row["read_at"] is None

    def test_read_and_unread_filter(self, client, incident, member):
        page(incident, member.user, reason="a")
        page(incident, member.user, reason="b")
        first = client.get(inbox_url(member.organization)).json()["results"][0]
        read = client.post(
            inbox_url(member.organization, "notification-read", pk=first["id"])
        )
        assert read.json()["read_at"] is not None
        # reading again keeps the first read time
        again = client.post(
            inbox_url(member.organization, "notification-read", pk=first["id"])
        )
        assert again.json()["read_at"] == read.json()["read_at"]

        unread = client.get(inbox_url(member.organization) + "?unread=true").json()[
            "results"
        ]
        assert len(unread) == 1

    def test_read_all(self, client, incident, member):
        page(incident, member.user, reason="a")
        page(incident, member.user, reason="b")
        response = client.post(inbox_url(member.organization, "notification-read-all"))
        assert response.json() == {"marked": 2}
        assert (
            client.get(inbox_url(member.organization) + "?unread=true").json()[
                "results"
            ]
            == []
        )

    def test_someone_elses_notification_is_404(self, client, incident, member):
        other = MembershipFactory(organization=member.organization)
        page(incident, other.user)
        theirs = Notification.objects.get(recipient=other.user, channel="in_app")
        url = inbox_url(member.organization, "notification-read", pk=theirs.pk)
        assert client.post(url).status_code == 404
        theirs.refresh_from_db()
        assert theirs.read_at is None

    def test_query_count(self, client, incident, member, django_assert_num_queries):
        for n in range(10):
            page(incident, member.user, reason=str(n))
        with django_assert_num_queries(2):  # membership, notifications + incidents
            client.get(inbox_url(member.organization))
