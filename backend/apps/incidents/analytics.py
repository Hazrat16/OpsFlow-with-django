"""Incident analytics, computed in the database: 3 queries whatever the
number of incidents.

Python equivalent, for reading (don't run this on 100k rows):
    acked = [i for i in incidents if i.acknowledged_at]
    mtta = sum((i.acknowledged_at - i.triggered_at for i in acked), timedelta()) / len(acked)
The ORM version sends one SELECT AVG(acknowledged_at - triggered_at) ... and
gets one number back.
"""

from datetime import datetime, timedelta, tzinfo

from django.db.models import Avg, Count, DurationField, ExpressionWrapper, F, Q
from django.db.models.functions import TruncDate

from .models import OPEN_STATUSES, Incident

Status = Incident.Status
Severity = Incident.Severity


def _duration(end_field: str):
    # end - triggered_at is an interval in Postgres. ExpressionWrapper tells
    # Django what type the expression returns: it can't infer that a
    # datetime minus a datetime is a duration.
    return ExpressionWrapper(
        F(end_field) - F("triggered_at"), output_field=DurationField()
    )


def _seconds(value: timedelta | None) -> float | None:
    return round(value.total_seconds(), 1) if value is not None else None


def incident_summary(
    organization, since: datetime, until: datetime, tz: tzinfo
) -> dict:
    """Incidents *triggered* in [since, until).

    MTTA (mean time to acknowledge) averages only incidents that were
    acknowledged; MTTR (mean time to resolve) only resolved ones. AVG skips
    NULLs, so the unfinished ones drop out without a filter. An incident
    resolved without an ack counts towards MTTR, not MTTA.
    """
    incidents = Incident.objects.filter(
        organization=organization, triggered_at__gte=since, triggered_at__lt=until
    )

    # Query 1: every count and both averages in one pass over the rows.
    # Count("id", filter=Q(...)) is SQL's COUNT(*) FILTER (WHERE ...).
    totals = incidents.aggregate(
        total=Count("id"),
        **{f"status__{s}": Count("id", filter=Q(status=s)) for s in Status.values},
        **{
            f"severity__{s}": Count("id", filter=Q(severity=s)) for s in Severity.values
        },
        mtta=Avg(_duration("acknowledged_at")),
        mttr=Avg(_duration("resolved_at")),
    )

    # Query 2: GROUP BY service. values() before annotate() is what makes
    # it a GROUP BY; order_by() replaces Incident.Meta.ordering.
    by_service = (
        incidents.values("service_id", "service__name", "service__slug")
        .annotate(
            count=Count("id"), open=Count("id", filter=Q(status__in=OPEN_STATUSES))
        )
        .order_by("-count", "service__name")
    )

    # Query 3: per day, where "day" is the day in the caller's timezone: an
    # incident at 23:30 UTC is "tomorrow" in Tokyo.
    per_day = dict(
        incidents.annotate(day=TruncDate("triggered_at", tzinfo=tz))
        .values("day")
        .annotate(count=Count("id"))
        .order_by("day")
        .values_list("day", "count")
    )
    # A chart wants every day, including the quiet ones the GROUP BY skips.
    first, last = (
        since.astimezone(tz).date(),
        (until - timedelta(microseconds=1)).astimezone(tz).date(),
    )
    days = [first + timedelta(days=n) for n in range((last - first).days + 1)]

    return {
        "since": since,
        "until": until,
        "total": totals["total"],
        "by_status": {s: totals[f"status__{s}"] for s in Status.values},
        "by_severity": {s: totals[f"severity__{s}"] for s in Severity.values},
        "mtta_seconds": _seconds(totals["mtta"]),
        "mttr_seconds": _seconds(totals["mttr"]),
        "by_service": [
            {
                "id": row["service_id"],
                "name": row["service__name"],
                "slug": row["service__slug"],
                "count": row["count"],
                "open": row["open"],
            }
            for row in by_service
        ],
        "daily": [{"date": day, "count": per_day.get(day, 0)} for day in days],
    }
