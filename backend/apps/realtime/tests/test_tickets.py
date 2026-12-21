"""Step 7.2: tickets. Issued over REST, single use, short-lived."""

import threading
from datetime import timedelta

import pytest
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from rest_framework.settings import api_settings
from rest_framework.throttling import ScopedRateThrottle

from apps.organizations.services import hash_token
from apps.organizations.tests.factories import MembershipFactory
from apps.realtime.models import WebSocketTicket
from apps.realtime.tasks import delete_old_tickets
from apps.realtime.tickets import issue_ticket, redeem_ticket

pytestmark = pytest.mark.django_db


class TestRedeem:
    def test_once(self, member, ticket):
        redeemed = redeem_ticket(ticket)
        assert (redeemed.user, redeemed.organization) == (
            member.user,
            member.organization,
        )
        assert redeem_ticket(ticket) is None

    def test_only_the_hash_is_stored(self, ticket):
        row = WebSocketTicket.objects.get()
        assert row.token_hash == hash_token(ticket)
        assert ticket not in row.token_hash

    def test_expired(self, ticket):
        WebSocketTicket.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        assert redeem_ticket(ticket) is None

    @pytest.mark.parametrize("token", [None, "", "not-a-ticket"])
    def test_missing_or_unknown(self, token):
        assert redeem_ticket(token) is None

    def test_lives_30_seconds(self, member):
        _, row = issue_ticket(user=member.user, organization=member.organization)
        assert row.expires_at - row.created_at == pytest.approx(
            timedelta(seconds=30), abs=timedelta(seconds=1)
        )


@pytest.mark.django_db(transaction=True)
def test_concurrent_redeems_one_wins():
    """Ten connections present the same ticket at the same moment."""
    member = MembershipFactory()
    token, _ = issue_ticket(user=member.user, organization=member.organization)
    start = threading.Barrier(10)
    results = []

    def attempt():
        try:
            start.wait()
            results.append(redeem_ticket(token) is not None)
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt) for _ in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(True) == 1


class TestEndpoint:
    def url(self, org):
        return reverse("ws-ticket", kwargs={"org_slug": org.slug})

    def test_issues_a_ticket(self, api_client, member):
        api_client.force_authenticate(member.user)  # a viewer is enough
        response = api_client.post(self.url(member.organization))
        assert response.status_code == 201
        body = response.json()
        assert body["path"] == f"/ws/orgs/{member.organization.slug}/"
        assert redeem_ticket(body["ticket"]).user == member.user

    def test_anonymous(self, api_client, member):
        assert api_client.post(self.url(member.organization)).status_code == 401

    def test_outsider(self, api_client, member):
        api_client.force_authenticate(MembershipFactory().user)
        assert api_client.post(self.url(member.organization)).status_code == 404

    def test_throttled(self, api_client, member, monkeypatch):
        monkeypatch.setattr(
            ScopedRateThrottle,
            "THROTTLE_RATES",
            {**api_settings.DEFAULT_THROTTLE_RATES, "ws_ticket": "2/min"},
        )
        api_client.force_authenticate(member.user)
        codes = [
            api_client.post(self.url(member.organization)).status_code for _ in range(3)
        ]
        assert codes == [201, 201, 429]


def test_old_tickets_are_cleaned_up(member, ticket):
    issue_ticket(user=member.user, organization=member.organization)  # fresh
    WebSocketTicket.objects.filter(token_hash=hash_token(ticket)).update(
        expires_at=timezone.now() - timedelta(days=2)
    )
    assert delete_old_tickets() == 1
    assert WebSocketTicket.objects.count() == 1
