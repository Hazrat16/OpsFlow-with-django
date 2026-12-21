import logging
from datetime import timedelta
from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .models import Notification

log = logging.getLogger(__name__)
Status = Notification.Status

MAX_RETRIES = 5


@shared_task(bind=True, max_retries=MAX_RETRIES)
def send_email_notification(self, notification_id: str) -> str:
    """Send one email notification, at most once per notification row.

    Idempotent: the row is locked, and only a *pending* row is sent. A
    duplicate run of this task (redelivery, a second worker) waits for the
    lock, then sees "sent" and does nothing.

    The remaining gap: if the worker dies after the SMTP server accepted the
    message but before the commit, the row is still pending and the email
    goes out again on redelivery. Email can't be exactly-once; this keeps
    the window to a few milliseconds. (Holding a row lock during an SMTP
    call is fine at this scale: it only blocks duplicates of this task.)
    """
    with transaction.atomic():
        notification = (
            Notification.objects.select_for_update(of=("self",))
            .select_related("recipient", "incident", "organization")
            .filter(pk=notification_id)
            .first()
        )
        if notification is None or notification.status != Status.PENDING:
            return "skipped"
        incident = notification.incident
        link = (
            f"{settings.FRONTEND_URL}/orgs/{notification.organization.slug}"
            f"/incidents/{incident.number}"
        )
        try:
            send_mail(
                subject=f"[OpsFlow] {notification.message}",
                message=f"{notification.message}\n\nOpen: {link}",
                from_email=None,
                recipient_list=[notification.recipient.email],
            )
        except (SMTPException, OSError) as exc:  # OSError: connection refused, DNS...
            if self.request.retries >= MAX_RETRIES:
                notification.status = Status.FAILED
                notification.save(update_fields=["status", "updated_at"])
                log.error(
                    "Email notification %s failed for good: %s", notification_id, exc
                )
                return "failed"
            # Exponential backoff: 30 s, 60 s, 2 min, 4 min, 8 min. Raising
            # leaves the transaction (rolled back: nothing changed).
            raise self.retry(exc=exc, countdown=30 * 2**self.request.retries) from exc
        notification.status = Status.SENT
        notification.sent_at = timezone.now()
        notification.save(update_fields=["status", "sent_at", "updated_at"])
    return "sent"


RETENTION = timedelta(days=90)


@shared_task
def purge_old_notifications() -> int:
    """Beat, nightly. Notifications are a delivery log, not history (the
    incident timeline is the history): keep 90 days."""
    deleted, _ = Notification.objects.filter(
        created_at__lt=timezone.now() - RETENTION
    ).delete()
    return deleted
