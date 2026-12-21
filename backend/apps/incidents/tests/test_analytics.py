"""Step 5.5: analytics, checked against numbers worked out by hand.

The fixture (all times UTC, range 1–4 Dec 2026):

 #  service  severity  triggered      acked after  resolved after  status
 1  A        sev1      1 Dec 10:00    10 min       60 min          resolved
 2  A        sev2      1 Dec 23:30    20 min       —               acknowledged
 3  B        sev3      3 Dec 12:00    —            30 min          resolved
 4  B        sev3      3 Dec 13:00    —            —               triggered
 -  A        sev1      20 Nov         (before the range: excluded)
 -  another org, 2 Dec               (excluded)

MTTA = mean(10, 20) min = 900 s      (only acknowledged incidents)
MTTR = mean(60, 30) min = 2700 s     (only resolved ones; #3 had no ack)
"""

from datetime import UTC, datetime, timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.incidents.models import Incident
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from apps.services.tests.factories import ServiceFactory

from .factories import IncidentFactory

pytestmark = pytest.mark.django_db
Status = Incident.Status
DEC = datetime(2026, 12, 1, tzinfo=UTC)
RANGE = "since=2026-12-01T00:00:00Z&until=2026-12-04T00:00:00Z"


def make(service, triggered, severity, ack=None, resolve=None):
    status = Status.TRIGGERED
    if ack is not None:
        status = Status.ACKNOWLEDGED
    if resolve is not None:
        status = Status.RESOLVED
    return IncidentFactory(
        service=service,
        severity=severity,
        status=status,
        triggered_at=triggered,
        acknowledged_at=triggered + timedelta(minutes=ack) if ack is not None else None,
        resolved_at=triggered + timedelta(minutes=resolve)
        if resolve is not None
        else None,
    )


@pytest.fixture
def history(org):
    a = ServiceFactory(organization=org, name="A")
    b = ServiceFactory(organization=org, name="B")
    make(a, DEC + timedelta(hours=10), "sev1", ack=10, resolve=60)
    make(a, DEC + timedelta(hours=23, minutes=30), "sev2", ack=20)
    make(b, DEC + timedelta(days=2, hours=12), "sev3", resolve=30)
    make(b, DEC + timedelta(days=2, hours=13), "sev3")
    make(a, DEC - timedelta(days=11), "sev1")
    make(ServiceFactory(), DEC + timedelta(days=1), "sev1")
    return a, b


@pytest.fixture
def as_viewer(api_client, org):
    api_client.force_authenticate(
        MembershipFactory(organization=org, role=Membership.Role.VIEWER).user
    )
    return api_client


def summary(client, org, query=RANGE):
    url = reverse("analytics-summary", kwargs={"org_slug": org.slug})
    return client.get(f"{url}?{query}")


def test_summary_matches_hand_computed_numbers(as_viewer, org, history):
    a, b = history
    response = summary(as_viewer, org)
    assert response.status_code == 200, response.json()
    data = response.json()
    assert data["total"] == 4
    assert data["by_status"] == {"triggered": 1, "acknowledged": 1, "resolved": 2}
    assert data["by_severity"] == {"sev1": 1, "sev2": 1, "sev3": 2, "sev4": 0}
    assert data["mtta_seconds"] == 900.0
    assert data["mttr_seconds"] == 2700.0
    assert data["by_service"] == [
        {"id": str(a.pk), "name": "A", "slug": a.slug, "count": 2, "open": 1},
        {"id": str(b.pk), "name": "B", "slug": b.slug, "count": 2, "open": 1},
    ]
    # Every day in the range, quiet ones included.
    assert data["daily"] == [
        {"date": "2026-12-01", "count": 2},
        {"date": "2026-12-02", "count": 0},
        {"date": "2026-12-03", "count": 2},
    ]


def test_days_follow_the_requested_timezone(as_viewer, org, history):
    # Tokyo is UTC+9: #2 (1 Dec 23:30 UTC) is on 2 Dec there. The range
    # (00:00 UTC to 00:00 UTC) is 09:00 to 09:00 in Tokyo, so it touches 4 days.
    data = summary(as_viewer, org, RANGE + "&tz=Asia/Tokyo").json()
    assert data["daily"] == [
        {"date": "2026-12-01", "count": 1},
        {"date": "2026-12-02", "count": 1},
        {"date": "2026-12-03", "count": 2},
        {"date": "2026-12-04", "count": 0},
    ]


def test_no_incidents_means_null_averages(as_viewer, org):
    data = summary(as_viewer, org).json()
    assert (data["total"], data["mtta_seconds"], data["mttr_seconds"]) == (
        0,
        None,
        None,
    )


def test_constant_number_of_queries(as_viewer, org, history, django_assert_num_queries):
    with django_assert_num_queries(4):  # membership + totals + by service + by day
        summary(as_viewer, org)


def test_default_range_is_the_last_30_days(as_viewer, org, service):
    now = timezone.now()
    make(service, now - timedelta(days=1), "sev1")
    make(service, now - timedelta(days=40), "sev1")
    data = summary(as_viewer, org, "").json()
    assert data["total"] == 1
    assert len(data["daily"]) in (
        30,
        31,
    )  # 30 days, touching 31 dates unless at midnight


@pytest.mark.parametrize(
    ("query", "field"),
    [
        ("tz=Mars/Olympus", "tz"),
        ("since=2026-12-04T00:00:00Z&until=2026-12-01T00:00:00Z", "since"),
        ("since=2025-01-01T00:00:00Z&until=2026-12-01T00:00:00Z", "since"),
        ("since=yesterday", "since"),
    ],
    ids=["bad-tz", "backwards", "too-long", "not-a-date"],
)
def test_invalid_parameters(as_viewer, org, query, field):
    response = summary(as_viewer, org, query)
    assert response.status_code == 400
    assert field in response.json()["error"]["details"]
