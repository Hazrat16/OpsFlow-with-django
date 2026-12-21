from datetime import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.core.models import BaseModel


def validate_timezone(value: str) -> None:
    try:
        ZoneInfo(value)
    except (ZoneInfoNotFoundError, ValueError):
        raise ValidationError("Unknown timezone.") from None
    if value not in available_timezones():
        # ZoneInfo also accepts odd paths like "posix/UTC"; keep to IANA names.
        raise ValidationError("Unknown timezone.")


class Schedule(BaseModel):
    """A rotation of people taking turns on call.

    Shifts are defined in the schedule's *local wall-clock time*: "handoff
    every 7 days at 09:00 Europe/Berlin, starting 2027-01-04". Across a DST
    change the handoff stays at 09:00 local, so that shift is 1 hour shorter
    or longer in real time. Adding timedelta(days=7) to a UTC instant would
    instead drift the handoff to 08:00 or 10:00 local. See oncall.py.
    """

    organization = models.ForeignKey(
        "organizations.Organization",
        on_delete=models.CASCADE,
        related_name="schedules",
    )
    name = models.CharField(max_length=100)
    timezone = models.CharField(max_length=64, validators=[validate_timezone])
    rotation_start = models.DateField(help_text="Local date of the first handoff.")
    handoff_time = models.TimeField(default=time(9, 0), help_text="Local time of day.")
    shift_days = models.PositiveSmallIntegerField(default=7)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(shift_days__gte=1) & Q(shift_days__lte=365),
                name="schedules_shift_days_range",
                violation_error_message="A shift is 1 to 365 days.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class RotationMember(models.Model):
    """One slot in the rotation order. Position 0 takes the first shift."""

    schedule = models.ForeignKey(
        Schedule, on_delete=models.CASCADE, related_name="rotation"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    position = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["position"]
        constraints = [
            models.UniqueConstraint(
                fields=["schedule", "position"],
                name="schedules_rotation_unique_position",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.schedule} #{self.position}"


class ScheduleOverride(BaseModel):
    """ "Alice covers for Bob from Friday 18:00 to Monday 09:00". Wins over
    the rotation; among overlapping overrides, the newest wins."""

    schedule = models.ForeignKey(
        Schedule, on_delete=models.CASCADE, related_name="overrides", db_index=False
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    start = models.DateTimeField()
    end = models.DateTimeField()

    class Meta:
        ordering = ["start"]
        indexes = [
            # on-call lookup: WHERE schedule_id = ? AND start <= at AND end > at
            models.Index(fields=["schedule", "end"], name="schedules_override_lookup"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end__gt=F("start")),
                name="schedules_override_end_after_start",
                violation_error_message="The end must be after the start.",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} on {self.schedule} from {self.start}"
