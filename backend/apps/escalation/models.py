from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import BaseModel

MAX_DELAY_MINUTES = 24 * 60  # see CELERY_BROKER_TRANSPORT_OPTIONS in settings
MAX_REPEATS = 9


class EscalationPolicy(BaseModel):
    """Who gets paged, in what order, when an incident isn't acknowledged.

    Level 0 is notified as soon as the incident triggers. If nobody
    acknowledges within level 0's delay_minutes, level 1 is notified, and
    so on. After the last level, the whole sequence runs again,
    repeat_count more times. Then it stops.
    """

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="escalation_policies",
    )
    name = models.CharField(max_length=100)
    repeat_count = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "escalation policies"
        constraints = [
            models.CheckConstraint(
                condition=Q(repeat_count__lte=MAX_REPEATS),
                name="escalation_policy_repeat_count_max",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class EscalationRule(models.Model):
    """One level of a policy: notify one person, or whoever is on call on
    one schedule, then wait delay_minutes for an acknowledgement."""

    policy = models.ForeignKey(
        EscalationPolicy, on_delete=models.CASCADE, related_name="rules"
    )
    level = models.PositiveSmallIntegerField()
    delay_minutes = models.PositiveSmallIntegerField()
    target_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,  # the rule means nothing without its target
        null=True,
        blank=True,
        related_name="+",
    )
    target_schedule = models.ForeignKey(
        "schedules.Schedule",
        # Deleting a schedule a policy pages would silently drop a level of
        # escalation: RESTRICT makes that a 409 (change the policy first),
        # while deleting the org (policies and all) still works. PROTECT
        # would block the org delete too.
        on_delete=models.RESTRICT,
        null=True,
        blank=True,
        related_name="escalation_rules",
    )

    class Meta:
        ordering = ["level"]
        constraints = [
            models.UniqueConstraint(
                fields=["policy", "level"], name="escalation_rule_unique_level"
            ),
            # Exactly one target: a user XOR a schedule. Two nullable FKs
            # plus this check is simpler than a generic relation, and keeps
            # real foreign keys (and their integrity) on both.
            models.CheckConstraint(
                condition=(
                    Q(target_user__isnull=False, target_schedule__isnull=True)
                    | Q(target_user__isnull=True, target_schedule__isnull=False)
                ),
                name="escalation_rule_exactly_one_target",
                violation_error_message="A rule targets either a user or a schedule.",
            ),
            models.CheckConstraint(
                condition=Q(delay_minutes__gte=1)
                & Q(delay_minutes__lte=MAX_DELAY_MINUTES),
                name="escalation_rule_delay_range",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.policy} level {self.level}"
