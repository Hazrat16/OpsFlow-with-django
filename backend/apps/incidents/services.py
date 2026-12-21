"""The incident lifecycle. The only code that changes an incident's status.

    triggered ──acknowledge──> acknowledged ──resolve──> resolved
        └───────────────────resolve──────────────────────┘

Every function here:
  * runs in one transaction, and writes exactly one IncidentEvent in that
    transaction (or none, for a no-op), so the timeline can't miss a change
    or record one that was rolled back;
  * locks the incident row first (SELECT ... FOR UPDATE), so two people
    pressing "acknowledge" at the same moment can't both succeed;
  * raises DRF exceptions (ADR 029): Conflict (409) for an illegal
    transition, ValidationError (400) for bad input.
"""

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.core.exceptions import Conflict
from apps.escalation.engine import start_escalation
from apps.organizations.models import Membership, Organization
from apps.organizations.services import require_responders

from .models import Comment, Incident, IncidentEvent

Status = Incident.Status
Kind = IncidentEvent.Kind
Role = Membership.Role

# The state machine as data: action → (statuses it may start from, result).
# A transition that isn't in this table is a 409.
TRANSITIONS = {
    "acknowledge": ({Status.TRIGGERED}, Status.ACKNOWLEDGED),
    "resolve": ({Status.TRIGGERED, Status.ACKNOWLEDGED}, Status.RESOLVED),
}
# The timestamp column each resulting status sets.
STATUS_TIMESTAMP = {
    Status.ACKNOWLEDGED: "acknowledged_at",
    Status.RESOLVED: "resolved_at",
}
EDITABLE_FIELDS = ("title", "description", "severity")


# -- numbering (5.1) -----------------------------------------------------------


def next_incident_number(organization: Organization) -> int:
    """Hand out the org's next incident number: 1, 2, 3...

    The naive version, `Max("number") + 1`, is a race: two requests read the
    same max and both insert the same number (the unique constraint then
    turns one of them into a 500). Here the increment happens in the
    database:

        UPDATE organization SET incident_counter = incident_counter + 1
        WHERE id = ?

    F("incident_counter") + 1 is computed by Postgres from the row's current
    value, not from a value Python read earlier. The UPDATE also locks the
    row until this transaction ends, so a second request's UPDATE waits,
    then increments the value the first one committed. Reading the counter
    back in the same transaction returns our own value.

    Must run inside a transaction: in autocommit mode the lock would be
    released between the UPDATE and the SELECT.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError(
            "next_incident_number() must run inside transaction.atomic()."
        )
    orgs = Organization.objects.filter(pk=organization.pk)
    orgs.update(incident_counter=F("incident_counter") + 1)
    return orgs.values_list("incident_counter", flat=True).get()


# -- helpers -------------------------------------------------------------------


def _record(incident: Incident, kind: str, actor, **data) -> IncidentEvent:
    return IncidentEvent.objects.create(
        incident=incident, kind=kind, actor=actor, data=data
    )


def _lock(incident: Incident) -> Incident:
    """Re-read the incident with a row lock, held until the transaction ends.

    The caller's copy may be stale: another request may have changed the
    status since it was loaded. Every decision is made on the locked copy.
    of=("self",) locks only the incident row, not the joined service/user rows.
    """
    return (
        Incident.objects.select_for_update(of=("self",))
        .select_related("service", "assignee", "created_by")
        .get(pk=incident.pk)
    )


def _resolve_assignee(organization_id, user_id):
    """user_id → User if they may be assigned incidents here (responder+)."""
    if user_id is None:
        return None
    users = require_responders(organization_id, [user_id], field="assignee")
    return next(iter(users.values()))


def _user_id(user) -> str | None:
    return str(user.pk) if user else None


# -- create (5.1) --------------------------------------------------------------


def create_incident(
    *,
    organization: Organization,
    service,
    title: str,
    actor,
    description: str = "",
    severity: str = Incident.Severity.SEV3,
    assignee_id=None,
) -> Incident:
    if service.organization_id != organization.pk:
        # The serializer only offers this org's services; this is the
        # last line of defence for any other caller.
        raise ValidationError({"service": "Unknown service."})
    if not service.is_active:
        raise ValidationError({"service": "This service is inactive."})
    assignee = _resolve_assignee(organization.pk, assignee_id)

    with transaction.atomic():
        incident = Incident.objects.create(
            organization=organization,
            service=service,
            number=next_incident_number(organization),
            # Step 0 is due now if anyone is to be paged (ADR 041).
            next_escalation_at=timezone.now() if service.escalation_policy_id else None,
            title=title,
            description=description,
            severity=severity,
            assignee=assignee,
            created_by=actor,
        )
        _record(
            incident,
            Kind.TRIGGERED,
            actor,
            severity=severity,
            assignee=_user_id(assignee),
        )
        start_escalation(incident)
    return incident


# -- transitions (5.2) ---------------------------------------------------------


def _transition(incident: Incident, action: str, actor) -> Incident:
    allowed_from, target = TRANSITIONS[action]
    with transaction.atomic():
        incident = _lock(incident)
        if incident.status not in allowed_from:
            raise Conflict(
                f"Can't {action} an incident that is {incident.status}.",
                code="invalid_transition",
            )
        previous = incident.status
        timestamp_field = STATUS_TIMESTAMP[target]
        incident.status = target
        setattr(incident, timestamp_field, timezone.now())
        # Nothing more to page for: the next escalation task will see the
        # new status and stop; clearing this keeps the overdue sweep quiet.
        incident.next_escalation_at = None
        incident.save(
            update_fields=[
                "status",
                timestamp_field,
                "next_escalation_at",
                "updated_at",
            ]
        )
        _record(incident, target, actor, **{"from": previous})
    return incident


def acknowledge_incident(*, incident: Incident, actor) -> Incident:
    return _transition(incident, "acknowledge", actor)


def resolve_incident(*, incident: Incident, actor) -> Incident:
    return _transition(incident, "resolve", actor)


def assign_incident(*, incident: Incident, assignee_id, actor) -> Incident:
    """Assign (or with assignee_id=None, unassign). Assigning the current
    assignee again is a no-op: no write, no event."""
    with transaction.atomic():
        incident = _lock(incident)
        if incident.status == Status.RESOLVED:
            raise Conflict(
                "Can't reassign a resolved incident.", code="invalid_transition"
            )
        assignee = _resolve_assignee(incident.organization_id, assignee_id)
        if incident.assignee_id == (assignee.pk if assignee else None):
            return incident
        previous = incident.assignee
        incident.assignee = assignee
        incident.save(update_fields=["assignee", "updated_at"])
        _record(
            incident,
            Kind.ASSIGNED,
            actor,
            **{"from": _user_id(previous), "to": _user_id(assignee)},
        )
    return incident


def update_incident(*, incident: Incident, actor, **changes) -> Incident:
    """Edit title / description / severity. Allowed on resolved incidents
    too (fixing a title for the postmortem). One "updated" event lists every
    field that actually changed; no change, no event."""
    unknown = set(changes) - set(EDITABLE_FIELDS)
    if unknown:
        raise TypeError(f"Not editable: {sorted(unknown)}")
    with transaction.atomic():
        incident = _lock(incident)
        diff = {
            field: {"from": getattr(incident, field), "to": value}
            for field, value in changes.items()
            if getattr(incident, field) != value
        }
        if not diff:
            return incident
        for field, change in diff.items():
            setattr(incident, field, change["to"])
        incident.save(update_fields=[*diff, "updated_at"])
        _record(incident, Kind.UPDATED, actor, changes=diff)
    return incident


# -- comments (5.3) ------------------------------------------------------------


def add_comment(*, incident: Incident, author, body: str) -> Comment:
    # No lock: a comment doesn't depend on the incident's state, and two
    # comments at once are both fine.
    with transaction.atomic():
        comment = Comment.objects.create(incident=incident, author=author, body=body)
        _record(incident, Kind.COMMENTED, author, comment=str(comment.pk))
    return comment
