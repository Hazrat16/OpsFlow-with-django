"""Pushing to sockets from synchronous code (views, services, Celery tasks).

group_send is async (it talks to Redis without blocking an event loop);
async_to_sync runs it from sync code and waits for it to finish.
"""

import json

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from rest_framework.renderers import JSONRenderer

from apps.incidents.models import IncidentEvent
from apps.incidents.serializers import IncidentEventSerializer, IncidentSerializer

from .groups import org_group, user_group


def _send(group: str, message: dict) -> None:
    async_to_sync(get_channel_layer().group_send)(group, message)


def broadcast_incident_event(event_id) -> None:
    """Runs after the transaction that wrote the event committed, so what
    it reads is what any other client would now read."""
    event = (
        IncidentEvent.objects.select_related(
            "actor", "incident__service", "incident__assignee", "incident__created_by"
        )
        .filter(pk=event_id)
        .first()
    )
    if event is None:  # deleted since (its org was deleted)
        return
    payload = {
        "type": "incident.event",
        "incident": IncidentSerializer(event.incident).data,
        "event": IncidentEventSerializer(event).data,
    }
    # Exactly the JSON the REST API would return: UUIDs and datetimes as
    # strings (the Redis layer serialises with msgpack, which knows neither).
    payload = json.loads(JSONRenderer().render(payload))
    _send(
        org_group(event.incident.organization_id),
        {"type": "incident.event", "payload": payload},
    )


def revoke(user_id, organization_id=None) -> None:
    """Close the user's sockets: in one org, or (None) everywhere."""
    _send(
        user_group(user_id),
        {
            "type": "session.revoke",
            "organization": str(organization_id) if organization_id else None,
        },
    )
