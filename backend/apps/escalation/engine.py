"""The escalation engine: page people until someone acknowledges.

    incident triggered ──> step 0: notify level 0, schedule step 1 in N min
                           step 1: still triggered? notify level 1, schedule step 2
                           ...     after the last level, start again at level 0,
                                   repeat_count more times; then stop.
    acknowledged / resolved ──> the next step finds that and stops.

Each step is one Celery task, scheduled with a countdown by the step before.
A step is a "check, then act" on the incident row, under a row lock:

  * the incident is no longer triggered     → stop (someone acknowledged)
  * incident.escalation_step != this step   → a duplicate run; do nothing
  * otherwise: notify, advance escalation_step, schedule the next step.

That makes every task idempotent: Celery delivers *at least* once (acks_late,
Redis visibility timeouts, the overdue sweep below), and running a step a
second time changes nothing. The notification itself is also idempotent
(unique key per incident + step + person), as a second line of defence.
"""

import logging
from datetime import timedelta
from functools import partial

from celery import shared_task
from django.db import OperationalError, transaction
from django.utils import timezone

from apps.incidents.models import Incident, IncidentEvent
from apps.notifications.services import notify
from apps.organizations.models import Membership
from apps.schedules.oncall import on_call_at

log = logging.getLogger(__name__)
Status = Incident.Status

# The sweep re-queues a step this late. The countdown task normally runs
# within seconds of being due; the sweep is for tasks that were lost.
SWEEP_GRACE = timedelta(minutes=2)


def start_escalation(incident: Incident) -> None:
    """Call inside the transaction that created the incident (with
    next_escalation_at already set). Queues step 0 once it commits: a worker
    must not look for an incident that isn't committed yet."""
    if incident.next_escalation_at is not None:
        transaction.on_commit(partial(escalate.delay, str(incident.pk), 0))


@shared_task(
    bind=True,
    # A DB hiccup (failover, connection reset): try again, waiting longer
    # each time (retry_backoff: 1 s, 2 s, 4 s ... with jitter).
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    max_retries=5,
)
def escalate(self, incident_id: str, step: int) -> str:
    return run_step(incident_id, step)


def run_step(incident_id: str, step: int) -> str:
    """One escalation step. Returns what happened (for logs and tests)."""
    now = timezone.now()
    with transaction.atomic():
        incident = (
            Incident.objects.select_for_update(of=("self",))
            .select_related("service__escalation_policy")
            .filter(pk=incident_id)
            .first()
        )
        if incident is None:
            return "gone"  # its org was deleted
        if incident.status != Status.TRIGGERED:
            return "stopped"
        if incident.escalation_step != step:
            return "duplicate"

        policy = incident.service.escalation_policy
        rules = (
            list(policy.rules.select_related("target_user", "target_schedule"))
            if policy
            else []
        )
        cycle, level = divmod(step, len(rules)) if rules else (0, 0)
        if not rules or cycle > policy.repeat_count:
            _finish(incident)
            return "exhausted"

        rule = rules[level]
        user = _target(incident, rule, now)
        if user is not None:
            notify(
                incident=incident,
                user=user,
                reason=f"escalation:{incident.pk}:{step}",
                message=(
                    f"#{incident.number} {incident.title} "
                    f"({incident.get_severity_display()}) on {incident.service.name}"
                ),
            )

        incident.escalation_step = step + 1
        incident.next_escalation_at = now + timedelta(minutes=rule.delay_minutes)
        incident.save(
            update_fields=["escalation_step", "next_escalation_at", "updated_at"]
        )
        IncidentEvent.objects.create(
            incident=incident,
            kind=IncidentEvent.Kind.ESCALATED,
            actor=None,
            data={
                "step": step,
                "level": level,
                "cycle": cycle,
                "notified": str(user.pk) if user else None,
                "schedule": str(rule.target_schedule_id)
                if rule.target_schedule_id
                else None,
            },
        )
        # The next step, after this one commits. If the incident is acked
        # in the meantime, that task finds out and stops.
        transaction.on_commit(
            partial(
                escalate.apply_async,
                args=(str(incident.pk), step + 1),
                countdown=rule.delay_minutes * 60,
            )
        )
    return "notified" if user else "nobody"


def _target(incident: Incident, rule, now):
    """The person this rule pages now, or None (nobody on call; or the
    rule's user has since left the org)."""
    if rule.target_schedule_id:
        return on_call_at(rule.target_schedule, now).user
    is_member = Membership.objects.filter(
        organization_id=incident.organization_id, user=rule.target_user
    ).exists()
    return rule.target_user if is_member else None


def _finish(incident: Incident) -> None:
    incident.next_escalation_at = None
    incident.save(update_fields=["next_escalation_at", "updated_at"])


@shared_task
def resume_overdue_escalations() -> int:
    """Beat, every minute: the safety net.

    A step's task can be lost (Redis restarted without persistence, a
    message purged, a bug). Any triggered incident whose next step is
    overdue gets that step queued again. If the original task is merely
    late rather than lost, both run, and the second one is a "duplicate".
    """
    overdue = Incident.objects.filter(
        status=Status.TRIGGERED, next_escalation_at__lte=timezone.now() - SWEEP_GRACE
    ).values_list("pk", "escalation_step")
    count = 0
    for incident_id, step in overdue:
        escalate.delay(str(incident_id), step)
        count += 1
    if count:
        log.warning("Re-queued %d overdue escalation step(s)", count)
    return count
