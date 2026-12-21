"""Step 5.1: per-org incident numbers, safe under concurrency."""

import importlib
import threading

import pytest
from django.apps import apps as django_apps
from django.db import connection

from apps.incidents import services
from apps.incidents.models import Incident
from apps.organizations.models import Organization
from apps.organizations.tests.factories import OrganizationFactory
from apps.services.tests.factories import ServiceFactory

from .factories import IncidentFactory

pytestmark = pytest.mark.django_db


def create(service, **kwargs):
    return services.create_incident(
        organization=service.organization,
        service=service,
        title="x",
        actor=None,
        **kwargs,
    )


def test_numbers_count_up_per_org():
    a, b = ServiceFactory(), ServiceFactory()
    assert [create(a).number for _ in range(3)] == [1, 2, 3]
    assert create(b).number == 1  # each org has its own sequence
    assert Organization.objects.get(pk=a.organization_id).incident_counter == 3


def test_a_failed_create_does_not_use_up_a_number(service, monkeypatch):
    # The counter UPDATE is in the same transaction as the INSERT: when the
    # transaction rolls back, so does the counter. No gaps from failures.
    def boom(*args, **kwargs):
        raise RuntimeError("event write failed")

    monkeypatch.setattr(services, "_record", boom)
    with pytest.raises(RuntimeError):
        create(service)
    monkeypatch.undo()

    assert not Incident.objects.exists()
    assert create(service).number == 1


def test_factory_keeps_the_counter_in_step(service):
    IncidentFactory(service=service)
    IncidentFactory(service=service)
    assert create(service).number == 3


def test_migration_backfills_counters_from_existing_incidents():
    migration = importlib.import_module(
        "apps.organizations.migrations.0003_organization_incident_counter"
    )
    with_incidents, empty = ServiceFactory(), OrganizationFactory()
    IncidentFactory(service=with_incidents, number=5)
    IncidentFactory(service=with_incidents, number=9)
    Organization.objects.update(incident_counter=0)  # as before the migration

    migration.backfill_counters(django_apps, schema_editor=None)

    assert (
        Organization.objects.get(pk=with_incidents.organization_id).incident_counter
        == 9
    )
    assert Organization.objects.get(pk=empty.pk).incident_counter == 0


@pytest.mark.django_db(transaction=True)
def test_counter_refuses_to_run_outside_a_transaction():
    # transaction=True: the test isn't wrapped in a transaction, so this
    # call really is in autocommit mode.
    with pytest.raises(RuntimeError, match="transaction"):
        services.next_incident_number(OrganizationFactory())


@pytest.mark.django_db(transaction=True)
def test_concurrent_creates_get_distinct_numbers():
    """8 threads, each with its own DB connection, create an incident at the
    same moment. With `Max("number") + 1` they read the same max, and all but
    one fail on the unique constraint (or, without it, share a number)."""
    service = ServiceFactory()
    service.organization  # load it now, not in 8 threads at once  # noqa: B018
    threads_count = 8
    start = threading.Barrier(threads_count)
    numbers, errors = [], []

    def worker():
        try:
            start.wait()
            numbers.append(create(service).number)
        except Exception as exc:  # noqa: BLE001 - collected and asserted below
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(threads_count)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert errors == []
    assert sorted(numbers) == list(range(1, threads_count + 1))
