from functools import partial

from django.db import transaction
from django.utils import timezone

from . import tasks
from .models import Notification

Channel = Notification.Channel
Status = Notification.Status


def notify(*, incident, user, reason: str, message: str) -> list[Notification]:
    """Notify `user` about `incident` on every channel, once per `reason`.

    In-app notifications are "sent" by existing. Email is queued for a
    worker after the surrounding transaction commits.

    get_or_create on the unique idempotency key: a second call with the same
    reason returns the existing rows and queues nothing. It is also safe
    under a race: if two calls insert at once, the unique index rejects one,
    and get_or_create catches that and fetches the winner's row.
    """
    notifications = []
    for channel in Channel.values:
        notification, created = Notification.objects.get_or_create(
            idempotency_key=f"{reason}:{user.pk}:{channel}",
            defaults={
                "organization_id": incident.organization_id,
                "recipient": user,
                "incident": incident,
                "channel": channel,
                "message": message[:300],
                **(
                    {"status": Status.SENT, "sent_at": timezone.now()}
                    if channel == Channel.IN_APP
                    else {}
                ),
            },
        )
        if created and channel == Channel.EMAIL:
            transaction.on_commit(
                partial(tasks.send_email_notification.delay, str(notification.pk))
            )
        notifications.append(notification)
    return notifications
