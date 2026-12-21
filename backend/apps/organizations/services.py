"""Write operations on organizations, members and invitations.

Views stay HTTP glue (auth, permissions, serialize); the rules and the
transactions live here, so they hold no matter who calls them (a view, the
admin, a Celery task, a test).

These functions raise DRF exceptions (PermissionDenied, Conflict, ...) so
views don't have to translate them. That ties this layer to DRF; Phase 5
introduces domain errors if a non-HTTP caller needs them (ADR 029).
"""

import hashlib
import secrets
import uuid
from functools import partial

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import exceptions, serializers

from apps.accounts.models import User
from apps.core.db import constraint_name
from apps.core.exceptions import Conflict, Gone

from . import tasks
from .models import ROLE_RANK, Invitation, Membership, Organization

Role = Membership.Role


# -- organizations -------------------------------------------------------------


def create_organization(*, name: str, slug: str, owner: User) -> Organization:
    """Create an org and make `owner` its owner: both rows or neither.

    Without the transaction, a failure between the two INSERTs would leave an
    org nobody belongs to: invisible to everyone, and its slug taken forever.
    """
    try:
        with transaction.atomic():
            organization = Organization.objects.create(name=name, slug=slug)
            Membership.objects.create(
                organization=organization, user=owner, role=Role.OWNER
            )
    except IntegrityError as exc:  # same slug created concurrently
        if constraint_name(exc) == "organizations_organization_slug_key":
            raise serializers.ValidationError(
                {"slug": "This slug is already taken."}
            ) from exc
        raise
    return organization


# -- members ---------------------------------------------------------------------


def _lock_owner_ids(organization: Organization) -> set:
    """Lock the org's owner rows until the transaction ends; return their ids.

    Two owners demoting each other at the same moment would both see "there
    are 2 owners, fine" and leave the org with none. SELECT ... FOR UPDATE
    makes the second transaction wait for the first to commit; it then
    re-reads the rows and sees only one owner left.
    """
    owners = Membership.objects.select_for_update().filter(
        organization=organization, role=Role.OWNER
    )
    return {m.pk for m in owners}


def change_role(*, membership: Membership, role: str, actor: Membership) -> Membership:
    """actor (admin or owner, checked by the view's permission) sets a role."""
    if not actor.is_owner:
        # PLAN.md §3: admins can't make owners, and can't touch owners.
        if role == Role.OWNER:
            raise exceptions.PermissionDenied(
                "Only an owner can make someone an owner."
            )
        if membership.is_owner:
            raise exceptions.PermissionDenied(
                "Only an owner can change an owner's role."
            )

    with transaction.atomic():
        owner_ids = _lock_owner_ids(membership.organization)
        # Use the locked rows, not membership.role: it may be stale.
        if membership.pk in owner_ids and role != Role.OWNER and len(owner_ids) == 1:
            raise Conflict(
                "An organization needs an owner. Make someone else owner first.",
                code="last_owner",
            )
        membership.role = role
        membership.save(update_fields=["role", "updated_at"])
    return membership


def remove_member(*, membership: Membership, actor: Membership) -> None:
    """Remove a member, or leave the org (membership == actor)."""
    leaving = membership.pk == actor.pk
    if not leaving:
        if not actor.has_role(Role.ADMIN):
            raise exceptions.PermissionDenied("Only admins can remove other members.")
        if membership.is_owner and not actor.is_owner:
            raise exceptions.PermissionDenied("Only an owner can remove an owner.")

    with transaction.atomic():
        owner_ids = _lock_owner_ids(membership.organization)
        if membership.pk in owner_ids and len(owner_ids) == 1:
            raise Conflict(
                "An organization needs an owner. Make someone else owner first.",
                code="last_owner",
            )
        membership.delete()


# -- invitations -------------------------------------------------------------------


def hash_token(token: str) -> str:
    # A plain, fast hash is right here, unlike for passwords: the token is
    # 256 random bits, so there's nothing to brute-force, and the lookup
    # needs the same hash every time (no per-row salt).
    return hashlib.sha256(token.encode()).hexdigest()


def create_invitation(
    *, organization: Organization, email: str, role: str, invited_by: User
) -> Invitation:
    email = email.strip().lower()
    if Membership.objects.filter(
        organization=organization, user__in=User.objects.with_email(email)
    ).exists():
        raise serializers.ValidationError({"email": "This user is already a member."})

    token = secrets.token_urlsafe(32)  # 256 bits from the OS's CSPRNG
    try:
        with transaction.atomic():
            # An expired pending invite would block a new one (one pending
            # per email): replace it. A live one is a real duplicate.
            pending = Invitation.objects.filter(
                organization=organization, email=email, accepted_at__isnull=True
            )
            pending.filter(expires_at__lte=timezone.now()).delete()
            if pending.exists():
                raise serializers.ValidationError(
                    {"email": "This email already has a pending invitation."}
                )
            invitation = Invitation.objects.create(
                organization=organization,
                email=email,
                role=role,
                token_hash=hash_token(token),
                invited_by=invited_by,
                expires_at=timezone.now() + settings.INVITATION_TTL,
            )
            # Queue the email only once the invitation is committed: a worker
            # could otherwise pick up the task before the row is visible to
            # it (or for a row that was rolled back). The task gets ids and
            # plain values, never model instances: arguments are serialized
            # to JSON and may be read minutes later.
            transaction.on_commit(
                partial(tasks.send_invitation_email.delay, str(invitation.pk), token)
            )
    except IntegrityError as exc:
        if constraint_name(exc) == "organizations_invitation_one_pending":
            raise serializers.ValidationError(
                {"email": "This email already has a pending invitation."}
            ) from exc
        raise
    return invitation


def accept_invitation(*, token: str, user: User) -> Membership:
    with transaction.atomic():
        # FOR UPDATE: two simultaneous accepts of one token are serialized,
        # so it's used exactly once. of=("self",) locks only the invitation,
        # not the joined organization row.
        invitation = (
            Invitation.objects.select_for_update(of=("self",))
            .select_related("organization")
            .filter(token_hash=hash_token(token))
            .first()
        )
        if invitation is None:
            raise exceptions.NotFound("Invitation not found.")
        if invitation.accepted_at is not None:
            raise Conflict(
                "This invitation has already been used.", code="invitation_used"
            )
        if invitation.expires_at <= timezone.now():
            raise Gone("This invitation has expired.", code="invitation_expired")
        if invitation.email != user.email.lower():
            # Don't say which address it was for.
            raise exceptions.PermissionDenied(
                "This invitation was sent to a different email address."
            )
        if Membership.objects.filter(
            organization=invitation.organization, user=user
        ).exists():
            raise Conflict(
                "You're already a member of this organization.", code="already_member"
            )

        membership = Membership.objects.create(
            organization=invitation.organization, user=user, role=invitation.role
        )
        invitation.accepted_at = timezone.now()
        invitation.save(update_fields=["accepted_at", "updated_at"])
    return membership


# -- shared checks ------------------------------------------------------------------

NOT_A_RESPONDER = "Must be a responder, admin or owner of this organization."


def require_responders(organization_id, user_ids, *, field: str | None = None) -> dict:
    """{user id: User} for ids that are responder+ members of the org, or a
    400: under `field`, or (field=None, for a serializer's validate_<field>,
    where DRF adds the field name itself) as a plain message. Used wherever someone is put on duty: incident
    assignee, schedule rotations and overrides, escalation rule targets.

    Viewers can't act on incidents, so putting one on duty is a bug. The
    message is the same for "not a member" and "no such user", so the
    endpoint can't be used to probe which accounts exist. One query.
    """
    wanted = {uuid.UUID(str(user_id)) for user_id in user_ids}
    memberships = Membership.objects.select_related("user").filter(
        organization_id=organization_id,
        user_id__in=wanted,
        role__in=[
            r for r, rank in ROLE_RANK.items() if rank >= ROLE_RANK[Role.RESPONDER]
        ],
    )
    found = {m.user_id: m.user for m in memberships}
    if set(found) != wanted:
        raise serializers.ValidationError(
            {field: [NOT_A_RESPONDER]} if field else [NOT_A_RESPONDER]
        )
    return found
