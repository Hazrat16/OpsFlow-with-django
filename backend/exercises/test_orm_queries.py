"""Checks for orm_queries.py. Don't edit this file."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.incidents.models import Incident
from apps.incidents.tests.factories import IncidentFactory
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.services.tests.factories import ServiceFactory

from . import orm_queries as q

pytestmark = pytest.mark.django_db

S, SEV = Incident.Status, Incident.Severity
NOW = timezone.now()


def ago(minutes):
    return NOW - timedelta(minutes=minutes)


@pytest.fixture
def data():
    """ACME: 3 services, 5 incidents. GLOBEX: same service slug and incident
    number 1, so any missing org filter shows up as a leak."""
    acme = OrganizationFactory(name="Acme", slug="acme")
    api = ServiceFactory(organization=acme, name="Public API", slug="api")
    db = ServiceFactory(organization=acme, name="Primary Database", slug="db")
    web = ServiceFactory(organization=acme, name="Web", slug="web")
    alice = UserFactory(email="alice@acme.test")
    bob = UserFactory(email="bob@acme.test")

    def inc(number, service, **kw):
        return IncidentFactory(service=service, number=number, **kw)

    inc(1, api, title="API 5xx spike", severity=SEV.SEV1, triggered_at=ago(10))
    inc(
        2,
        api,
        title="API latency",
        severity=SEV.SEV2,
        status=S.ACKNOWLEDGED,
        assignee=alice,
        triggered_at=ago(60),
        acknowledged_at=ago(55),
    )
    inc(
        3,
        db,
        title="DB failover",
        description="replica lag",
        severity=SEV.SEV1,
        status=S.RESOLVED,
        assignee=bob,
        triggered_at=ago(300),
        acknowledged_at=ago(280),
        resolved_at=ago(240),
    )
    inc(
        4,
        db,
        title="Disk usage warning",
        severity=SEV.SEV3,
        status=S.RESOLVED,
        triggered_at=ago(600),
        resolved_at=ago(570),
    )
    inc(
        5,
        api,
        title="Payments timeout",
        description="Stripe API errors",
        severity=SEV.SEV2,
        triggered_at=ago(30),
    )

    globex = OrganizationFactory(name="Globex", slug="globex")
    g_api = ServiceFactory(organization=globex, name="API", slug="api")
    IncidentFactory(
        service=g_api,
        number=1,
        title="API down",
        severity=SEV.SEV1,
        triggered_at=ago(5),
    )
    IncidentFactory(
        service=g_api,
        number=2,
        title="Old outage",
        status=S.RESOLVED,
        triggered_at=ago(1000),
        resolved_at=ago(100),
    )
    return {"acme": acme, "globex": globex, "web": web, "alice": alice}


def numbers(qs):
    return [i.number for i in qs]


# ── Part A ──
def test_open_incidents(data):
    assert numbers(q.open_incidents(data["acme"])) == [1, 5, 2]


def test_open_incidents_returns_a_queryset(data):
    # Lazy and chainable: the caller can still filter/slice in SQL.
    assert numbers(q.open_incidents(data["acme"])[:1]) == [1]


def test_incidents_for_service_slug(data, django_assert_num_queries):
    with django_assert_num_queries(1):
        assert numbers(q.incidents_for_service_slug(data["acme"], "db")) == [3, 4]
    assert numbers(q.incidents_for_service_slug(data["acme"], "nope")) == []


def test_orgs_owned_by():
    alice = UserFactory()
    b = OrganizationFactory(name="Beta")
    a = OrganizationFactory(name="Alpha")
    MembershipFactory(user=alice, organization=b, role=Membership.Role.OWNER)
    MembershipFactory(user=alice, organization=a, role=Membership.Role.OWNER)
    MembershipFactory(user=alice, role=Membership.Role.RESPONDER)  # a third org
    MembershipFactory(role=Membership.Role.OWNER)  # someone else's org
    assert list(q.orgs_owned_by(alice)) == [a, b]


# ── Part B ──
def test_unassigned_critical(data):
    assert numbers(q.unassigned_critical(data["acme"])) == [1, 5]


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("api", [1, 5, 2]),  # titles, a description, and the "Public API" service
        ("STRIPE", [5]),  # description only, case-insensitive
        ("database", [3, 4]),  # service name only
        ("nothing-matches", []),
    ],
)
def test_search_incidents(data, text, expected):
    assert numbers(q.search_incidents(data["acme"], text)) == expected


def test_slow_acknowledgements(data):
    assert numbers(q.slow_acknowledgements(data["acme"], 10)) == [3]
    assert numbers(q.slow_acknowledgements(data["acme"], 2)) == [2, 3]


# ── Part C ──
def test_incident_counts_by_status(data, django_assert_num_queries):
    with django_assert_num_queries(1):
        counts = q.incident_counts_by_status(data["acme"])
    assert counts == {"triggered": 2, "acknowledged": 1, "resolved": 2}


def test_services_with_open_counts(data):
    rows = [(s.name, s.open_count) for s in q.services_with_open_counts(data["acme"])]
    assert rows == [("Public API", 3), ("Primary Database", 0), ("Web", 0)]


def test_mean_time_to_resolve(data, django_assert_num_queries):
    with django_assert_num_queries(1):
        assert q.mean_time_to_resolve(data["acme"]) == timedelta(minutes=45)
    assert q.mean_time_to_resolve(OrganizationFactory()) is None


# ── Part D ──
def test_incident_feed_is_one_query(data, django_assert_num_queries):
    with django_assert_num_queries(1):
        feed = q.incident_feed(data["acme"])
    assert [row["number"] for row in feed] == [1, 5, 2, 3, 4]
    assert feed[1] == {
        "number": 5,
        "title": "Payments timeout",
        "service": "Public API",
        "assignee": None,
    }
    assert feed[2]["assignee"] == "alice@acme.test"


def test_services_with_open_incidents_is_two_queries(data, django_assert_num_queries):
    with django_assert_num_queries(2):
        result = [
            (s.name, [i.number for i in s.open_incidents])
            for s in q.services_with_open_incidents(data["acme"])
        ]
    assert result == [("Primary Database", []), ("Public API", [1, 5, 2]), ("Web", [])]
