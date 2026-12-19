from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.core.models import BaseModel


class Organization(BaseModel):
    """The tenant. Every tenant-owned row in OpsFlow points at one of these."""

    name = models.CharField(max_length=100)
    # Appears in URLs: /api/v1/orgs/<slug>/...
    slug = models.SlugField(max_length=50, unique=True)
    # Convenience many-to-many *through* Membership: org.members.all() and
    # user.organizations.all(). The Membership table is still the source of truth.
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="Membership",
        related_name="organizations",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            # SlugField accepts "Acme-Corp"; URLs should only ever see "acme-corp".
            models.CheckConstraint(
                condition=Q(slug=Lower("slug")),
                name="organizations_org_slug_lowercase",
                violation_error_message="Slug must be lowercase.",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class MembershipRole(models.TextChoices):
    # Defined at module level, not nested in Membership: a class body is not an
    # enclosing scope, so Membership.Meta could not see a nested `Role`.
    OWNER = "owner", "Owner"  # stored value, human-readable label
    ADMIN = "admin", "Admin"
    RESPONDER = "responder", "Responder"
    VIEWER = "viewer", "Viewer"


class Membership(BaseModel):
    """A user's role in one organization. One row per (organization, user)."""

    Role = MembershipRole  # so callers can write Membership.Role.OWNER

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,  # org deleted → its memberships go too
        related_name="memberships",  # org.memberships.all()
        # No separate index: the unique (organization, user) index below starts
        # with organization_id, so Postgres already uses it for org lookups.
        db_index=False,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,  # a string, never `User` directly (see ADR 008)
        on_delete=models.CASCADE,  # user deleted → they leave every org
        related_name="memberships",  # user.memberships.all()
    )
    role = models.CharField(
        max_length=20,
        choices=Role.choices,
        default=Role.VIEWER,  # least privilege unless stated otherwise
    )

    class Meta:
        ordering = ["organization", "role"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"],
                name="organizations_membership_unique_org_user",
                violation_error_message="This user is already a member of the organization.",
            ),
            # `choices` is only checked by forms/serializers. This makes the
            # database reject a bad role too (raw SQL, bulk_update, bugs).
            models.CheckConstraint(
                condition=Q(role__in=MembershipRole.values),
                name="organizations_membership_role_valid",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.organization} ({self.role})"
