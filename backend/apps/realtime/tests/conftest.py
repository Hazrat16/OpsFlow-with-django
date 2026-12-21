import pytest
from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator

from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from apps.realtime.tickets import issue_ticket
from config.asgi import application

ORIGIN = (b"origin", b"http://localhost:3000")


@pytest.fixture
def member():
    return MembershipFactory(role=Membership.Role.VIEWER)


@pytest.fixture
def ticket(member):
    token, _ = issue_ticket(user=member.user, organization=member.organization)
    return token


def socket(slug, ticket=None, origin=ORIGIN):
    """A test client for the real ASGI app (Origin check, ticket auth,
    routing, consumer): no server, no network."""
    path = f"/ws/orgs/{slug}/" + (f"?ticket={ticket}" if ticket else "")
    return WebsocketCommunicator(application, path, headers=[origin] if origin else [])


def run(scenario):
    """Run an async test scenario (a function returning a coroutine) from a
    sync test. No pytest-asyncio needed.

    Consumer tests use django_db(transaction=True): the consumer reads the
    database through database_sync_to_async, which closes connections that
    are inside a transaction, so data must really be committed (as in
    production), not held in the test's usual rolled-back transaction.
    That also means on_commit callbacks run for real.
    """

    async def main():
        return await scenario()

    return async_to_sync(main)()
