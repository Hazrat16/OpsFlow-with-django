import secrets

from django.conf import settings
from django.utils import timezone

from apps.organizations.services import hash_token

from .models import WebSocketTicket


def issue_ticket(*, user, organization) -> tuple[str, WebSocketTicket]:
    """Returns (the ticket to give the client, the stored row)."""
    token = secrets.token_urlsafe(32)
    row = WebSocketTicket.objects.create(
        token_hash=hash_token(token),
        user=user,
        organization=organization,
        expires_at=timezone.now() + settings.WS_TICKET_TTL,
    )
    return token, row


def redeem_ticket(token: str | None) -> WebSocketTicket | None:
    """The ticket's row if this call is the one that used it, else None.

    One conditional UPDATE does the check and the use together:

        UPDATE ... SET used_at = now
        WHERE token_hash = ? AND used_at IS NULL AND expires_at > now

    Postgres runs it atomically per row, so if two connections present the
    same ticket at once, exactly one UPDATE matches (rowcount 1); the other
    sees used_at already set and matches nothing. No SELECT-then-UPDATE race,
    and no lock to hold.
    """
    if not token:
        return None
    now = timezone.now()
    tickets = WebSocketTicket.objects.filter(
        token_hash=hash_token(token), used_at__isnull=True, expires_at__gt=now
    )
    if tickets.update(used_at=now) != 1:
        return None
    return (
        WebSocketTicket.objects.select_related("user", "organization")
        .filter(token_hash=hash_token(token))
        .get()
    )
