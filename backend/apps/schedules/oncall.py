"""Who is on call at a given instant. Pure calculation plus two queries.

The rotation is a sequence of shifts in local wall-clock time:

    shift n starts at  (rotation_start + n × shift_days) at handoff_time, local
    and is taken by    rotation[n mod len(rotation)]

To find the shift for an instant, convert the instant to local time and count
local calendar days since rotation_start. Days, not hours: across a DST change
a local day is 23 or 25 hours long, and counting hours would put the handoff
an hour off.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from .models import RotationMember, Schedule, ScheduleOverride


@dataclass(frozen=True)
class OnCall:
    user: object | None  # a User, or None: nobody (no rotation / before start)
    source: str  # "override" | "rotation" | "none"
    start: datetime | None  # when this person's turn started
    end: datetime | None  # when it ends (for the rotation: the next handoff)


@dataclass(frozen=True)
class Shift:
    index: int
    start: datetime
    end: datetime


def shift_at(schedule: Schedule, at: datetime) -> Shift | None:
    """The rotation shift containing `at`, or None before the rotation starts."""
    tz = ZoneInfo(schedule.timezone)
    local = at.astimezone(tz)
    days = (local.date() - schedule.rotation_start).days
    if local.time() < schedule.handoff_time:
        days -= 1  # before today's handoff: still yesterday's shift-day
    if days < 0:
        return None
    index = days // schedule.shift_days
    first_day = schedule.rotation_start + timedelta(days=index * schedule.shift_days)

    def handoff(day) -> datetime:
        # Build the wall-clock time in tz, then convert to UTC. The
        # conversion matters twice:
        #  * Python subtracts two datetimes with the *same* tzinfo as wall
        #    clocks: 09:00 Sunday − 09:00 Saturday = 24 h, even across the
        #    DST change when only 23 h pass. In UTC the difference is real.
        #  * A time DST skips (02:30 on the spring-forward night) exists only
        #    in tz's arithmetic; astimezone() resolves it to a real instant
        #    (fold=0: the offset from before the change, so 03:30 local).
        local = datetime.combine(day, schedule.handoff_time, tzinfo=tz)
        return local.astimezone(UTC)

    return Shift(
        index=index,
        start=handoff(first_day),
        end=handoff(first_day + timedelta(days=schedule.shift_days)),
    )


def current_rotation(schedule: Schedule) -> list:
    """The rotation's users in order, skipping people who have left the org
    (their rows stay, so they come back in place if they rejoin)."""
    rows = (
        RotationMember.objects.filter(
            schedule=schedule,
            user__memberships__organization_id=schedule.organization_id,
        )
        .select_related("user")
        .order_by("position")
    )
    return [row.user for row in rows]


def on_call_at(schedule: Schedule, at: datetime) -> OnCall:
    override = (
        ScheduleOverride.objects.filter(
            schedule=schedule,
            start__lte=at,
            end__gt=at,
            user__memberships__organization_id=schedule.organization_id,
        )
        .select_related("user")
        .order_by("-created_at")
        .first()
    )
    if override is not None:
        return OnCall(override.user, "override", override.start, override.end)

    rotation = current_rotation(schedule)
    shift = shift_at(schedule, at)
    if not rotation or shift is None:
        return OnCall(None, "none", None, None)
    return OnCall(
        rotation[shift.index % len(rotation)], "rotation", shift.start, shift.end
    )
