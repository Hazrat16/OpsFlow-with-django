"""ws://<host>/ws/orgs/<org_slug>/?ticket=<ticket>

Server → client messages (JSON):
    {"type": "incident.event", "incident": {...}, "event": {...}}
        an incident changed; "incident" is its full current state (as in
        GET /incidents/<n>/), "event" the timeline entry (as in /timeline/).

Client → server messages are ignored. When the user loses access (removed
from the org, account deactivated) the server closes with code 4403.

Node comparison: like a socket.io namespace per org, where the "rooms" are
channel-layer groups shared by every server process through Redis.
"""

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.organizations.models import Membership

from .groups import org_group, user_group

ACCESS_REVOKED = 4403  # 4000–4999: application-defined close codes


class OrgEventsConsumer(AsyncJsonWebsocketConsumer):
    async def connect(self):
        user = self.scope["user"]
        slug = self.scope["url_route"]["kwargs"]["org_slug"]
        self.joined: list[str] = []
        org_id = await self._authorised_org_id(user, slug)
        if org_id is None:
            # Closing before accept() rejects the handshake: the client sees
            # HTTP 403 and never gets a socket. One answer for no ticket, a
            # used or expired ticket, a ticket for another org and a
            # non-member: nothing to probe.
            await self.close()
            return
        self.organization_id = org_id
        self.joined = [org_group(org_id), user_group(user.pk)]
        for group in self.joined:
            await self.channel_layer.group_add(group, self.channel_name)
        await self.accept()

    async def disconnect(self, code):
        for group in self.joined:
            await self.channel_layer.group_discard(group, self.channel_name)

    async def receive_json(self, content, **kwargs):
        pass  # read-only stream; actions go through the REST API

    # -- group message handlers: "type": "incident.event" → incident_event() --

    async def incident_event(self, message):
        await self.send_json(message["payload"])

    async def session_revoke(self, message):
        org = message.get("organization")
        if org is None or org == str(self.organization_id):
            await self.close(code=ACCESS_REVOKED)

    @database_sync_to_async
    def _authorised_org_id(self, user, slug):
        """The org id if the ticket was for this org and the user is
        (still) a member of it: membership can end in the 30 s a ticket
        lives. Any role may watch: everyone can read incidents."""
        if not user.is_authenticated:
            return None
        membership = (
            Membership.objects.filter(
                user=user,
                organization_id=self.scope["ticket_org_id"],
                organization__slug=slug,
            )
            .only("organization_id")
            .first()
        )
        return membership.organization_id if membership else None
