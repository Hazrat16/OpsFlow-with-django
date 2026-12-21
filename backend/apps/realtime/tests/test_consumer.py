"""Steps 7.2 + 7.3 over a WebSocket: who may connect, what they receive,
and losing access while connected.

Plan DoD: unauthenticated / non-member / reused-ticket connections rejected;
WebsocketCommunicator tests for the broadcast.
"""

from datetime import timedelta

import pytest
from channels.db import database_sync_to_async
from django.utils import timezone

from apps.incidents import services as incidents
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from apps.realtime.consumers import ACCESS_REVOKED
from apps.realtime.models import WebSocketTicket
from apps.realtime.tickets import issue_ticket
from apps.services.tests.factories import ServiceFactory

from .conftest import run, socket

pytestmark = pytest.mark.django_db(transaction=True)


async def connects(slug, ticket=None, **kwargs) -> bool:
    ws = socket(slug, ticket, **kwargs)
    connected, _ = await ws.connect()
    await ws.disconnect()
    return connected


# -- who may connect (7.2) -----------------------------------------------------------


def test_member_with_a_ticket_connects(member, ticket):
    assert run(lambda: connects(member.organization.slug, ticket))


def test_no_ticket(member):
    assert not run(lambda: connects(member.organization.slug))


def test_unknown_ticket(member):
    assert not run(lambda: connects(member.organization.slug, "made-up"))


def test_ticket_works_once(member, ticket):
    async def scenario():
        first = await connects(member.organization.slug, ticket)
        second = await connects(member.organization.slug, ticket)
        return first, second

    assert run(scenario) == (True, False)


def test_expired_ticket(member, ticket):
    WebSocketTicket.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
    assert not run(lambda: connects(member.organization.slug, ticket))


def test_ticket_for_another_org(member, ticket):
    # The user is a member of both orgs, but the ticket names the first.
    other = MembershipFactory(user=member.user).organization
    assert not run(lambda: connects(other.slug, ticket))


def test_removed_from_the_org_after_getting_the_ticket(member, ticket):
    member.delete()
    assert not run(lambda: connects(member.organization.slug, ticket))


def test_deactivated_user(member, ticket):
    member.user.is_active = False
    member.user.save()
    assert not run(lambda: connects(member.organization.slug, ticket))


@pytest.mark.parametrize(
    "origin", [(b"origin", b"https://evil.example"), None], ids=["foreign", "missing"]
)
def test_origin_must_be_the_frontend(member, ticket, origin):
    assert not run(lambda: connects(member.organization.slug, ticket, origin=origin))


def test_a_rejected_origin_doesnt_use_up_the_ticket(member, ticket):
    # The Origin check runs before the ticket is redeemed.
    assert not run(lambda: connects(member.organization.slug, ticket, origin=None))
    assert run(lambda: connects(member.organization.slug, ticket))


# -- what they receive (7.3) ------------------------------------------------------------


@pytest.fixture
def incident(member):
    responder = MembershipFactory(
        organization=member.organization, role=Membership.Role.RESPONDER
    ).user
    service = ServiceFactory(organization=member.organization)
    return incidents.create_incident(
        organization=member.organization,
        service=service,
        title="DB down",
        actor=responder,
    )


def acknowledge(incident):
    # Committed for real (transaction=True), so the broadcast queued with
    # on_commit runs as the service returns.
    incidents.acknowledge_incident(incident=incident, actor=incident.created_by)


def test_receives_incident_changes(member, ticket, incident):
    async def scenario():
        ws = socket(member.organization.slug, ticket)
        assert (await ws.connect())[0]
        await database_sync_to_async(acknowledge)(incident)
        message = await ws.receive_json_from(timeout=2)
        await ws.disconnect()
        return message

    message = run(scenario)
    assert message["type"] == "incident.event"
    assert message["event"]["kind"] == "acknowledged"
    assert message["event"]["actor"]["id"] == str(incident.created_by_id)
    # The full current incident, in the REST shape: a client can update its
    # list row without a request.
    assert message["incident"]["number"] == incident.number
    assert message["incident"]["status"] == "acknowledged"
    assert message["incident"]["service"]["id"] == str(incident.service_id)


def test_other_orgs_changes_are_not_received(member, ticket):
    elsewhere = MembershipFactory(role=Membership.Role.RESPONDER)
    service = ServiceFactory(organization=elsewhere.organization)

    def change_elsewhere():
        incidents.create_incident(
            organization=elsewhere.organization,
            service=service,
            title="theirs",
            actor=elsewhere.user,
        )

    async def scenario():
        ws = socket(member.organization.slug, ticket)
        await ws.connect()
        await database_sync_to_async(change_elsewhere)()
        nothing = await ws.receive_nothing(timeout=0.3)
        await ws.disconnect()
        return nothing

    assert run(scenario)


def test_client_messages_are_ignored(member, ticket):
    async def scenario():
        ws = socket(member.organization.slug, ticket)
        await ws.connect()
        await ws.send_json_to({"type": "incident.event", "payload": {"forged": True}})
        nothing = await ws.receive_nothing(timeout=0.3)
        await ws.disconnect()
        return nothing

    assert run(scenario)


# -- losing access while connected ---------------------------------------------------------


def close_code(ws_output) -> int | None:
    return ws_output.get("code") if ws_output["type"] == "websocket.close" else None


def test_removed_member_is_disconnected(member, ticket):
    def remove():
        Membership.objects.filter(pk=member.pk).delete()

    async def scenario():
        ws = socket(member.organization.slug, ticket)
        await ws.connect()
        await database_sync_to_async(remove)()
        return close_code(await ws.receive_output(timeout=2))

    assert run(scenario) == ACCESS_REVOKED


def test_leaving_one_org_keeps_the_other_socket(member, ticket):
    other = MembershipFactory(user=member.user)
    other_ticket, _ = issue_ticket(user=member.user, organization=other.organization)

    def leave_other():
        Membership.objects.filter(pk=other.pk).delete()

    async def scenario():
        mine = socket(member.organization.slug, ticket)
        theirs = socket(other.organization.slug, other_ticket)
        await mine.connect()
        await theirs.connect()
        await database_sync_to_async(leave_other)()
        closed = close_code(await theirs.receive_output(timeout=2))
        still_open = await mine.receive_nothing(timeout=0.3)
        await mine.disconnect()
        return closed, still_open

    assert run(scenario) == (ACCESS_REVOKED, True)


def test_deactivated_user_is_disconnected(member, ticket):
    def deactivate():
        member.user.is_active = False
        member.user.save()

    async def scenario():
        ws = socket(member.organization.slug, ticket)
        await ws.connect()
        await database_sync_to_async(deactivate)()
        return close_code(await ws.receive_output(timeout=2))

    assert run(scenario) == ACCESS_REVOKED
