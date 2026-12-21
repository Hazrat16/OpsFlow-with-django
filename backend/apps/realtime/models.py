from django.conf import settings
from django.db import models

from apps.core.models import BaseModel


class WebSocketTicket(BaseModel):
    """A one-time pass to open one WebSocket for one org.

    Why not the JWT? A browser can't set an Authorization header on a
    WebSocket, so the credential would go in the URL (?token=...), where
    proxies and server logs record it, and a 15-minute access token in a
    log is a usable token. A ticket in a log is worthless: it is redeemed
    once, within 30 seconds, by the first connection that presents it.

    Like invitations (ADR 031), only the SHA-256 of the ticket is stored.
    """

    token_hash = models.CharField(max_length=64, unique=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    organization = models.ForeignKey(
        "organizations.Organization", on_delete=models.CASCADE, related_name="+"
    )
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return f"WS ticket for {self.user_id} in {self.organization_id}"
