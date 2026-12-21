import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.models import BaseModel


class IncidentStatus(models.TextChoices):
    TRIGGERED = "triggered", "Triggered"
    ACKNOWLEDGED = "acknowledged", "Acknowledged"
    RESOLVED = "resolved", "Resolved"


class IncidentSeverity(models.TextChoices):
    SEV1 = "sev1", "SEV1 · Critical"
    SEV2 = "sev2", "SEV2 · High"
    SEV3 = "sev3", "SEV3 · Moderate"
    SEV4 = "sev4", "SEV4 · Low"


class Incident(BaseModel):
    """A production problem on one service, moving through
    triggered → acknowledged → resolved (or triggered → resolved).

    Status transitions happen only in apps/incidents/services.py.
    The constraints below make sure that even a buggy caller can't store an
    impossible state (e.g. "resolved" with no resolved_at).
    """

    Status = IncidentStatus
    Severity = IncidentSeverity

    # Denormalised: service already knows its org, but every incident query is
    # tenant-scoped, so the org is stored (and indexed) on the incident itself.
    # clean() checks that it matches service.organization.
    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="incidents",
        db_index=False,  # every index below starts with organization
    )
    service = models.ForeignKey(
        "services.Service",
        # RESTRICT, not PROTECT: you can't delete a service that has incidents,
        # but deleting the whole org (which deletes the incidents too) works.
        on_delete=models.RESTRICT,
        related_name="incidents",
    )
    # Human-friendly per-org number (#1, #2...), also used in URLs:
    # /orgs/acme/incidents/42/. Allocated by services.next_incident_number().
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    severity = models.CharField(
        max_length=10, choices=IncidentSeverity.choices, default=IncidentSeverity.SEV3
    )
    status = models.CharField(
        max_length=20, choices=IncidentStatus.choices, default=IncidentStatus.TRIGGERED
    )

    # The people stay optional: deleting a user must not delete incident history.
    assignee = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_incidents",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_incidents",
    )

    # When the problem started. Usually equal to created_at, but an alert can
    # report a start time earlier than the moment we stored the row.
    # Pass the function timezone.now (no parentheses), so it runs per row.
    triggered_at = models.DateTimeField(default=timezone.now)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    # Escalation progress (apps/escalation/engine.py). escalation_step counts
    # the steps already taken: the next task to run is for this step, and a
    # task for any other step is a stale duplicate. next_escalation_at is
    # when that step is due; None when nothing is pending (no policy,
    # acknowledged, resolved, or the policy ran out).
    escalation_step = models.PositiveIntegerField(default=0, editable=False)
    next_escalation_at = models.DateTimeField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-triggered_at"]
        indexes = [
            # Incident list: WHERE organization_id = ? AND status = ?
            #                ORDER BY triggered_at DESC
            models.Index(
                fields=["organization", "status", "-triggered_at"],
                name="incidents_org_status_time",
            ),
            # Unfiltered list + analytics time ranges: WHERE organization_id = ?
            #   AND triggered_at BETWEEN ? AND ?  ORDER BY triggered_at DESC
            models.Index(
                fields=["organization", "-triggered_at"], name="incidents_org_time"
            ),
            # The overdue-escalation sweep (beat, every minute). Partial: only
            # the few incidents with a pending step are in the index.
            models.Index(
                fields=["next_escalation_at"],
                condition=Q(next_escalation_at__isnull=False),
                name="incidents_escalation_due",
            ),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "number"],
                name="incidents_unique_org_number",
                violation_error_message="This incident number is already used in the organization.",
            ),
            models.CheckConstraint(
                condition=Q(number__gte=1), name="incidents_number_positive"
            ),
            models.CheckConstraint(
                condition=Q(status__in=IncidentStatus.values),
                name="incidents_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(severity__in=IncidentSeverity.values),
                name="incidents_severity_valid",
            ),
            # resolved_at is set if and only if the incident is resolved.
            models.CheckConstraint(
                condition=(
                    Q(status=IncidentStatus.RESOLVED, resolved_at__isnull=False)
                    | (~Q(status=IncidentStatus.RESOLVED) & Q(resolved_at__isnull=True))
                ),
                name="incidents_resolved_at_matches_status",
                violation_error_message="resolved_at must be set exactly when status is resolved.",
            ),
            # triggered: never acknowledged. acknowledged: must have acknowledged_at.
            # resolved: either (it may have been resolved without an ack).
            models.CheckConstraint(
                condition=(
                    Q(status=IncidentStatus.TRIGGERED, acknowledged_at__isnull=True)
                    | Q(
                        status=IncidentStatus.ACKNOWLEDGED,
                        acknowledged_at__isnull=False,
                    )
                    | Q(status=IncidentStatus.RESOLVED)
                ),
                name="incidents_acknowledged_at_matches_status",
                violation_error_message="acknowledged_at doesn't match the status.",
            ),
            # Time can't run backwards. NULL passes: SQL CHECK treats unknown as OK.
            models.CheckConstraint(
                condition=Q(acknowledged_at__gte=F("triggered_at"))
                | Q(acknowledged_at__isnull=True),
                name="incidents_ack_after_trigger",
                violation_error_message="Can't be acknowledged before it was triggered.",
            ),
            models.CheckConstraint(
                condition=Q(resolved_at__gte=F("triggered_at"))
                | Q(resolved_at__isnull=True),
                name="incidents_resolve_after_trigger",
                violation_error_message="Can't be resolved before it was triggered.",
            ),
        ]

    def __str__(self) -> str:
        return f"#{self.number} {self.title}"

    def clean(self):
        # A rule that spans two tables can't be a CHECK constraint, and Django
        # has no composite foreign keys, so the tenant match is checked here
        # (and again in the Phase 5 service layer, which doesn't rely on forms).
        # *_id attributes read the FK column without querying the related row.
        if (
            self.service_id
            and self.organization_id
            and self.service.organization_id != self.organization_id
        ):
            raise ValidationError(
                {"service": "Service belongs to a different organization."}
            )


OPEN_STATUSES = (IncidentStatus.TRIGGERED, IncidentStatus.ACKNOWLEDGED)


class IncidentEventKind(models.TextChoices):
    TRIGGERED = "triggered", "Triggered"
    ACKNOWLEDGED = "acknowledged", "Acknowledged"
    RESOLVED = "resolved", "Resolved"
    ASSIGNED = "assigned", "Assigned"
    UPDATED = "updated", "Updated"
    COMMENTED = "commented", "Commented"
    ESCALATED = "escalated", "Escalated"  # actor is None: the system did it


class IncidentEvent(models.Model):
    """One line of an incident's timeline: who did what, when.

    Append-only: an audit log you can edit is not an audit log. save()
    refuses updates, and a Postgres trigger (migration 0002) rejects UPDATE
    statements that bypass save(), such as queryset.update(). The one update
    allowed is the one Django itself makes when a user is deleted:
    actor → NULL (on_delete=SET_NULL).

    No BaseModel: an append-only row has no updated_at.

    `data` holds what is specific to the kind, e.g. for "assigned":
    {"from": "<user id>" | null, "to": "<user id>" | null}. It stores ids, not
    names or emails: the frontend resolves them from the member list, and a
    deleted user's email doesn't live on forever in the log.
    """

    Kind = IncidentEventKind

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident = models.ForeignKey(
        Incident,
        on_delete=models.CASCADE,  # deleting the org deletes everything
        related_name="events",
        db_index=False,  # covered by the (incident, created_at) index
    )
    # null = done by the system (escalation, Phase 6) or by a deleted user.
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",  # no user.incidentevent_set: nobody needs it
    )
    kind = models.CharField(max_length=20, choices=IncidentEventKind.choices)
    data = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            # Timeline: WHERE incident_id = ? ORDER BY created_at
            models.Index(
                fields=["incident", "created_at"], name="incidents_event_timeline"
            ),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=IncidentEventKind.values),
                name="incidents_event_kind_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.kind} on incident {self.incident_id}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise TypeError("IncidentEvent is append-only; create a new event instead.")
        super().save(*args, **kwargs)


class Comment(BaseModel):
    """A note on an incident. Adding one also writes a "commented" event, so
    the timeline shows who said something when; the text lives here."""

    incident = models.ForeignKey(
        Incident,
        on_delete=models.CASCADE,
        related_name="comments",
        db_index=False,  # covered by the (incident, created_at) index
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,  # the comment outlives its author's account
        null=True,
        related_name="+",
    )
    body = models.TextField()

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["incident", "created_at"], name="incidents_comment_list"
            ),
        ]
        constraints = [
            # Serializers reject blank bodies too; this stops every other path.
            models.CheckConstraint(
                condition=~Q(body=""), name="incidents_comment_body_not_empty"
            ),
        ]

    def __str__(self) -> str:
        return f"Comment on incident {self.incident_id}"
