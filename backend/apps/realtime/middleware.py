from urllib.parse import parse_qs

from channels.db import database_sync_to_async
from channels.middleware import BaseMiddleware
from django.contrib.auth.models import AnonymousUser

from .tickets import redeem_ticket


class TicketAuthMiddleware(BaseMiddleware):
    """Authenticates a WebSocket from ?ticket=..., like DRF's authentication
    classes do for a request. Sets:

        scope["user"]          the ticket's user, or AnonymousUser
        scope["ticket_org_id"] the org the ticket was issued for, or None

    It only identifies; the consumer decides what that user may do
    (authorisation), as views and permission classes do over HTTP.
    """

    async def __call__(self, scope, receive, send):
        query = parse_qs(scope.get("query_string", b"").decode())
        token = query.get("ticket", [None])[0]
        # The ORM is synchronous: database_sync_to_async runs it in a thread
        # (and closes the connection properly), so the event loop isn't blocked.
        ticket = await database_sync_to_async(redeem_ticket)(token)
        scope = {
            **scope,
            "user": ticket.user
            if ticket and ticket.user.is_active
            else AnonymousUser(),
            "ticket_org_id": ticket.organization_id if ticket else None,
        }
        return await super().__call__(scope, receive, send)
