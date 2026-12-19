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

    Status transitions are written by service-layer functions in Phase 5.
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
    # Human-friendly per-org number (#1, #2...). Assigned safely under
    # concurrency in Phase 5.1; for now the caller provides it.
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
