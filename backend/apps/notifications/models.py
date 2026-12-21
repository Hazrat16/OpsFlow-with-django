from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel


class Channel(models.TextChoices):
    EMAIL = "email", "Email"
    IN_APP = "in_app", "In-app"


class DeliveryStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SENT = "sent", "Sent"
    FAILED = "failed", "Failed"


class Notification(BaseModel):
    """One message to one person on one channel.

    idempotency_key names the *reason* for the message, e.g.
    "escalation:<incident>:<step>:<user>:email". It is unique, so running
    the code that creates a notification twice (a task delivered twice, a
    retry) finds the existing row instead of paging someone twice.
    """

    Channel = Channel
    Status = DeliveryStatus

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="notifications",
        db_index=False,
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
        db_index=False,  # covered by the inbox index
    )
    incident = models.ForeignKey(
        "incidents.Incident", on_delete=models.CASCADE, related_name="notifications"
    )
    channel = models.CharField(max_length=10, choices=Channel.choices)
    status = models.CharField(
        max_length=10, choices=DeliveryStatus.choices, default=DeliveryStatus.PENDING
    )
    idempotency_key = models.CharField(max_length=200, unique=True)
    message = models.CharField(max_length=300)
    sent_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # Inbox: WHERE recipient = ? AND organization = ? AND channel = 'in_app'
            #        ORDER BY created_at DESC
            # Partial: email rows never appear in an inbox, so they're left out.
            models.Index(
                fields=["recipient", "organization", "-created_at"],
                condition=Q(channel="in_app"),
                name="notifications_inbox",
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(channel__in=Channel.values),
                name="notifications_channel_valid",
            ),
            models.CheckConstraint(
                condition=Q(status__in=DeliveryStatus.values),
                name="notifications_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(status=DeliveryStatus.SENT, sent_at__isnull=False)
                | (~Q(status=DeliveryStatus.SENT) & Q(sent_at__isnull=True)),
                name="notifications_sent_at_matches_status",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.channel} to {self.recipient_id}: {self.message}"
