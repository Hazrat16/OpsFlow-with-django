"""Why signals here, when the rest of the code calls services directly:
events are written in several places (incident services, the escalation
engine) and memberships end in several ways (removed, left, user deleted,
org deleted, all through cascades). A receiver on the model catches all of
them, and the apps that write the rows don't need to know about WebSockets.

Each receiver only *schedules* work with on_commit:
  * nothing is sent for a transaction that rolls back;
  * robust=True: if Redis is down, the error is logged and the request
    still succeeds. The data is committed; a missed live update is fixed by
    the next page load. Without it, the exception would reach the caller
    after the commit, and the client would get a 500 for a change that
    actually happened.
"""

from functools import partial

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from apps.incidents.models import IncidentEvent
from apps.organizations.models import Membership

from .broadcast import broadcast_incident_event, revoke


@receiver(post_save, sender=IncidentEvent, dispatch_uid="realtime.incident_event")
def on_incident_event(sender, instance, created, **kwargs):
    if created:  # always true: events are append-only
        transaction.on_commit(
            partial(broadcast_incident_event, instance.pk), robust=True
        )


@receiver(post_delete, sender=Membership, dispatch_uid="realtime.membership_deleted")
def on_membership_deleted(sender, instance, **kwargs):
    transaction.on_commit(
        partial(revoke, instance.user_id, instance.organization_id), robust=True
    )


@receiver(
    post_save, sender=settings.AUTH_USER_MODEL, dispatch_uid="realtime.user_saved"
)
def on_user_saved(sender, instance, created, **kwargs):
    if not created and not instance.is_active:
        transaction.on_commit(partial(revoke, instance.pk), robust=True)
