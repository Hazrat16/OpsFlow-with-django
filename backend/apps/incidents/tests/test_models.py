from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.incidents.models import Incident
from apps.services.tests.factories import ServiceFactory

from .factories import IncidentFactory

pytestmark = pytest.mark.django_db

Status = Incident.Status


def test_str():
    assert str(IncidentFactory.build(number=42, title="DB down")) == "#42 DB down"


def test_defaults():
    incident = IncidentFactory()
    assert incident.status == Status.TRIGGERED
    assert incident.severity == Incident.Severity.SEV3
    assert incident.triggered_at is not None
    assert incident.acknowledged_at is None and incident.resolved_at is None


def test_factory_keeps_incident_in_its_services_org():
    incident = IncidentFactory()
    assert incident.organization_id == incident.service.organization_id


class TestNumbering:
    def test_number_unique_within_org(self):
        incident = IncidentFactory(number=1)
        with pytest.raises(IntegrityError), transaction.atomic():
            IncidentFactory(service=incident.service, number=1)

    def test_same_number_in_different_orgs(self):
        IncidentFactory(number=1)
        IncidentFactory(number=1)
        assert Incident.objects.filter(number=1).count() == 2

    def test_number_must_be_positive(self):
        with pytest.raises(IntegrityError), transaction.atomic():
            IncidentFactory(number=0)


class TestEnumsEnforcedByDb:
    @pytest.mark.parametrize("field", ["status", "severity"])
    def test_unknown_value_rejected(self, field):
        with pytest.raises(IntegrityError), transaction.atomic():
            IncidentFactory(**{field: "bogus"})


class TestLifecycleConsistency:
    """The CHECK constraints accept exactly the states the lifecycle can reach."""

    T0 = timezone.now()
    LATER = T0 + timedelta(minutes=5)

    @pytest.mark.parametrize(
        ("status", "acknowledged_at", "resolved_at"),
        [
            (Status.TRIGGERED, None, None),
            (Status.ACKNOWLEDGED, LATER, None),
            (Status.RESOLVED, LATER, LATER),  # triggered → acknowledged → resolved
            (Status.RESOLVED, None, LATER),  # resolved without an ack
        ],
    )
    def test_valid_states(self, status, acknowledged_at, resolved_at):
        IncidentFactory(
            status=status,
            triggered_at=self.T0,
            acknowledged_at=acknowledged_at,
            resolved_at=resolved_at,
        )

    @pytest.mark.parametrize(
        ("status", "acknowledged_at", "resolved_at"),
        [
            (Status.RESOLVED, None, None),  # resolved, but no resolved_at
            (Status.TRIGGERED, None, LATER),  # resolved_at on an open incident
            (Status.ACKNOWLEDGED, LATER, LATER),  # resolved_at on an open incident
            (Status.ACKNOWLEDGED, None, None),  # acknowledged, but no acknowledged_at
            (Status.TRIGGERED, LATER, None),  # acknowledged_at while still triggered
            (
                Status.ACKNOWLEDGED,
                T0 - timedelta(minutes=1),
                None,
            ),  # ack before trigger
            (
                Status.RESOLVED,
                None,
                T0 - timedelta(minutes=1),
            ),  # resolved before trigger
        ],
    )
    def test_impossible_states_rejected_by_db(
        self, status, acknowledged_at, resolved_at
    ):
        with pytest.raises(IntegrityError), transaction.atomic():
            IncidentFactory(
                status=status,
                triggered_at=self.T0,
                acknowledged_at=acknowledged_at,
                resolved_at=resolved_at,
            )

    def test_validation_reports_impossible_state(self):
        incident = IncidentFactory.build(
            service=ServiceFactory(), status=Status.RESOLVED, resolved_at=None
        )
        with pytest.raises(ValidationError, match="resolved_at must be set"):
            incident.full_clean()


class TestTenantConsistency:
    def test_clean_rejects_service_from_another_org(self):
        incident = IncidentFactory.build(service=ServiceFactory())
        incident.organization = ServiceFactory().organization  # a different tenant
        with pytest.raises(ValidationError) as exc:
            incident.full_clean()
        assert "service" in exc.value.message_dict


class TestPeopleAreOptional:
    def test_deleting_users_keeps_the_incident(self):
        reporter, oncall = UserFactory(), UserFactory()
        incident = IncidentFactory(created_by=reporter, assignee=oncall)

        reporter.delete()
        oncall.delete()

        incident.refresh_from_db()
        assert incident.created_by is None
        assert incident.assignee is None


class TestIndexes:
    """Postgres picks the indexes we designed for the main list queries.

    The planner chooses by cost, from table statistics, so the test needs data
    shaped like production (mostly resolved, a few open), plus ANALYZE to
    collect statistics. `SET LOCAL enable_seqscan = off` (scoped to this test's
    transaction) rules out a full scan, which a table this small would
    otherwise get.

    We assert *which index* serves the filter, not the exact plan shape: for a
    handful of matching rows Postgres may prefer a bitmap scan plus a cheap
    in-memory sort over reading the index in order, and that's a good plan.
    """

    @pytest.fixture
    def org_with_history(self):
        service = ServiceFactory()
        org = service.organization
        now = timezone.now()
        # bulk_create: one INSERT for all rows instead of 305 separate ones.
        Incident.objects.bulk_create(
            Incident(
                organization=org,
                service=service,
                number=n,
                title=f"Incident {n}",
                status=Status.TRIGGERED if n <= 5 else Status.RESOLVED,
                triggered_at=now - timedelta(hours=n),
                resolved_at=None
                if n <= 5
                else now - timedelta(hours=n) + timedelta(minutes=30),
            )
            for n in range(1, 306)
        )
        with connection.cursor() as cursor:
            cursor.execute("ANALYZE incidents_incident")
        return org

    def _plan(self, queryset):
        with connection.cursor() as cursor:
            cursor.execute("SET LOCAL enable_seqscan = off")
        return queryset.explain()

    def test_open_incident_list_uses_org_status_time_index(self, org_with_history):
        qs = Incident.objects.filter(
            organization=org_with_history, status=Status.TRIGGERED
        ).order_by("-triggered_at")
        assert "on incidents_org_status_time" in self._plan(qs)

    def test_time_range_uses_org_time_index(self, org_with_history):
        since = timezone.now() - timedelta(days=7)
        qs = Incident.objects.filter(
            organization=org_with_history, triggered_at__gte=since
        ).order_by("-triggered_at")
        assert "on incidents_org_time" in self._plan(qs)
