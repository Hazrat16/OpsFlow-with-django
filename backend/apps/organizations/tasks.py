from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

from .models import Invitation


# @shared_task binds to whichever Celery app is running (config/celery.py)
# without importing it here: reusable apps don't import the project.
@shared_task
def send_invitation_email(invitation_id: str, token: str) -> str:
    """Runs in the worker, maybe seconds after the request finished.

    The world may have changed since then: the invitation can be revoked
    (deleted) or accepted already. Check, then act.

    The token is in the task message, so it sits in Redis until a worker
    takes it: unavoidable for an email sent in the background (the email
    must contain it). Redis listens on localhost only (docker-compose.yml)
    and the message is deleted once acknowledged.
    """
    invitation = (
        Invitation.objects.select_related("organization")
        .filter(pk=invitation_id, accepted_at__isnull=True)
        .first()
    )
    if invitation is None:
        return "skipped"

    # The token goes after "#": browsers never send the fragment to a
    # server, so it can't end up in access logs or Referer headers. The
    # frontend reads it with JavaScript and POSTs it to /invitations/accept/.
    link = f"{settings.FRONTEND_URL}/invitations/accept#token={token}"
    send_mail(
        subject=f"You're invited to {invitation.organization.name} on OpsFlow",
        message=(
            f"You've been invited to join {invitation.organization.name} "
            f"as {invitation.get_role_display()}.\n\n"
            f"Accept: {link}\n\n"
            f"This link expires on {invitation.expires_at:%Y-%m-%d %H:%M} UTC."
        ),
        from_email=None,  # DEFAULT_FROM_EMAIL
        recipient_list=[invitation.email],
    )
    return "sent"


@shared_task
def delete_expired_invitations() -> int:
    """Beat, nightly. An expired invitation can't be accepted (410), and it
    stops blocking a new invite to the same email anyway; this only keeps
    the table from growing forever. Accepted ones stay (who invited whom)."""
    deleted, _ = Invitation.objects.filter(
        accepted_at__isnull=True, expires_at__lte=timezone.now()
    ).delete()
    return deleted
