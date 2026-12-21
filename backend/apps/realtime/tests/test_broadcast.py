"""Step 7.3 at the channel-layer level: what is sent, when, and what
happens when the layer is down."""

import asyncio

import pytest
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from channels_redis.core import RedisChannelLayer
from django.db import transaction
from django.urls import reverse

from apps.escalation import engine
from apps.escalation.tests.factories import EscalationPolicyFactory
from apps.incidents import services as incidents
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from apps.realtime.groups import org_group
from apps.services.tests.factories import ServiceFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role


@pytest.fixture
def responder():
    return MembershipFactory(role=Role.RESPONDER)


@pytest.fixture
def listener(responder):
    """A fake socket: a channel in the org's group. Returns a function that
    reads the next message, or None if nothing arrives."""
    layer = get_channel_layer()
    async_to_sync(layer.group_add)(
        org_group(responder.organization_id), "test.listener"
    )

    async def receive(timeout):
        try:
            return await asyncio.wait_for(layer.receive("test.listener"), timeout)
        except TimeoutError:
            return None

    return lambda timeout=0.5: async_to_sync(receive)(timeout)


def create(responder, **kwargs):
    service = kwargs.pop("service", None) or ServiceFactory(
        organization=responder.organization
    )
    return incidents.create_incident(
        organization=responder.organization,
        service=service,
        title="DB down",
        actor=responder.user,
        **kwargs,
    )


def test_payload_matches_the_rest_api(
    api_client, responder, listener, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        incident = create(responder)
    message = listener()
    assert message["type"] == "incident.event"
    payload = message["payload"]

    api_client.force_authenticate(responder.user)
    org = responder.organization.slug
    rest_incident = api_client.get(
        reverse("incident-detail", kwargs={"org_slug": org, "number": incident.number})
    ).json()
    rest_event = api_client.get(
        reverse(
            "incident-timeline",
            kwargs={"org_slug": org, "incident_number": incident.number},
        )
    ).json()["results"][0]
    assert payload == {
        "type": "incident.event",
        "incident": rest_incident,
        "event": rest_event,
    }


def test_nothing_is_sent_before_commit(
    responder, listener, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=False):
        create(responder)
    assert listener(0.2) is None


def test_nothing_is_sent_for_a_rolled_back_change(
    responder, listener, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        try:
            with transaction.atomic():
                create(responder)
                raise RuntimeError("rolled back")
        except RuntimeError:
            pass
    assert listener(0.2) is None


def test_one_message_per_event(responder, listener, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        incident = create(responder)
        incidents.add_comment(incident=incident, author=responder.user, body="looking")
        incidents.resolve_incident(incident=incident, actor=responder.user)
    kinds = [listener()["payload"]["event"]["kind"] for _ in range(3)]
    assert kinds == ["triggered", "commented", "resolved"]
    assert listener(0.2) is None


def test_escalations_are_broadcast_too(
    responder, listener, django_capture_on_commit_callbacks
):
    # Events written by the engine (not incidents.services) go out as well:
    # that's why the broadcast hangs off the model, not the service.
    policy = EscalationPolicyFactory(
        organization=responder.organization, targets=[responder.user]
    )
    service = ServiceFactory(
        organization=responder.organization, escalation_policy=policy
    )
    incident = create(responder, service=service)
    with django_capture_on_commit_callbacks(execute=True):
        engine.run_step(str(incident.pk), 0)
    message = listener()
    assert message["payload"]["event"]["kind"] == "escalated"
    assert message["payload"]["event"]["actor"] is None


def test_a_broken_channel_layer_doesnt_fail_the_request(
    api_client, responder, monkeypatch, django_capture_on_commit_callbacks, caplog
):
    """Redis down: the acknowledgement is committed and the client gets its
    200. The failed broadcast is logged (on_commit(robust=True))."""
    incident = create(responder)

    async def down(*args, **kwargs):
        raise ConnectionError("redis is down")

    monkeypatch.setattr(type(get_channel_layer()), "group_send", down)
    api_client.force_authenticate(responder.user)
    url = reverse(
        "incident-acknowledge",
        kwargs={"org_slug": responder.organization.slug, "number": incident.number},
    )
    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.post(url)
    assert response.status_code == 200
    incident.refresh_from_db()
    assert incident.status == "acknowledged"
    assert "redis is down" in caplog.text


# -- the real Redis layer ------------------------------------------------------------


def test_redis_channel_layer_delivers_between_instances(settings):
    """Two layer instances stand in for two server processes: a group_send
    through one reaches a channel registered through the other."""
    hosts = ["redis://localhost:6379/14"]  # a test-only DB
    sender, receiver = RedisChannelLayer(hosts=hosts), RedisChannelLayer(hosts=hosts)

    async def scenario():
        try:
            channel = await receiver.new_channel()
        except OSError:
            return "no-redis"
        await receiver.group_add("org.test", channel)
        await sender.group_send(
            "org.test", {"type": "incident.event", "payload": {"n": 1}}
        )
        message = await asyncio.wait_for(receiver.receive(channel), 2)
        await receiver.group_discard("org.test", channel)
        await sender.close_pools()
        await receiver.close_pools()
        return message

    message = async_to_sync(scenario)()
    if message == "no-redis":
        pytest.skip("Redis isn't running (docker compose up -d redis)")
    assert message == {"type": "incident.event", "payload": {"n": 1}}
