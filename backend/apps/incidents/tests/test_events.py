"""IncidentEvent is append-only, enforced in Python and in Postgres."""

import pytest
from django.db import DatabaseError, IntegrityError, connection, transaction

from apps.accounts.tests.factories import UserFactory
from apps.incidents import services
from apps.incidents.models import Comment, IncidentEvent

pytestmark = pytest.mark.django_db


def test_save_refuses_to_update_an_event(incident):
    event = incident.events.get()
    event.kind = IncidentEvent.Kind.RESOLVED
    with pytest.raises(TypeError, match="append-only"):
        event.save()


@pytest.mark.parametrize(
    "change", [{"kind": "resolved"}, {"data": {"forged": True}}], ids=["kind", "data"]
)
def test_database_rejects_updates_that_skip_save(incident, change):
    # queryset.update() is one SQL UPDATE; IncidentEvent.save() never runs.
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        incident.events.update(**change)


def test_database_rejects_changing_who_did_it(incident):
    # Rewriting the actor is forging the log. (Setting it to NULL is allowed:
    # that's what deleting the user does, see below.)
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        incident.events.update(actor=UserFactory())


def test_deleting_a_user_keeps_their_events(incident, responder):
    # Django applies on_delete=SET_NULL with an UPDATE; the trigger allows
    # exactly that change.
    services.acknowledge_incident(incident=incident, actor=responder)
    responder.delete()
    events = list(incident.events.all())
    assert len(events) == 2
    assert all(e.actor is None for e in events)


def test_deleting_the_org_deletes_its_events(incident):
    incident.organization.delete()
    assert not IncidentEvent.objects.exists()


def test_comment_body_cant_be_empty(incident):
    with pytest.raises(IntegrityError), transaction.atomic():
        Comment.objects.create(incident=incident, body="")


def test_timeline_query_uses_the_timeline_index(service):
    """5.4: WHERE incident_id = ? ORDER BY created_at uses the
    (incident, created_at) index. As in test_models.TestIndexes, we assert
    the index, not the plan's shape: for 6 matching rows Postgres may pick a
    bitmap scan plus a tiny in-memory sort, which is a good plan."""
    incidents = [
        services.create_incident(
            organization=service.organization,
            service=service,
            title=f"#{n}",
            actor=None,
        )
        for n in range(50)
    ]
    for incident in incidents:
        for n in range(5):
            services.add_comment(incident=incident, author=None, body=str(n))
    with connection.cursor() as cursor:
        cursor.execute("ANALYZE incidents_incidentevent")
        cursor.execute("SET LOCAL enable_seqscan = off")
    plan = (
        IncidentEvent.objects.filter(incident=incidents[7])
        .order_by("created_at")
        .explain()
    )
    assert "on incidents_event_timeline" in plan
