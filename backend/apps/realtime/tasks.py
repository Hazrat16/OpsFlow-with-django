from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .models import WebSocketTicket


@shared_task
def delete_old_tickets() -> int:
    """Beat, nightly. A ticket is useless 30 s after it's issued; the rows
    are kept a day, which is enough to look into a connection problem."""
    deleted, _ = WebSocketTicket.objects.filter(
        expires_at__lt=timezone.now() - timedelta(days=1)
    ).delete()
    return deleted
