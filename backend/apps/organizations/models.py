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
    # The last incident number handed out in this org (#1, #2...). Only
    # apps.incidents.services.next_incident_number() changes it, with an
    # atomic UPDATE ... SET incident_counter = incident_counter + 1.
    incident_counter = models.PositiveIntegerField(default=0, editable=False)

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


# Roles an invitation can grant. Owners are made by promotion only.
INVITABLE_ROLES = [
    MembershipRole.ADMIN,
    MembershipRole.RESPONDER,
    MembershipRole.VIEWER,
]

# The RBAC matrix (PLAN.md §3) is a hierarchy: each role can do everything
# the roles below it can. So "may X?" is "is my role at least Y?".
ROLE_RANK = {
    MembershipRole.VIEWER: 1,
    MembershipRole.RESPONDER: 2,
    MembershipRole.ADMIN: 3,
    MembershipRole.OWNER: 4,
}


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

    def has_role(self, minimum: str) -> bool:
        """has_role(Role.ADMIN) is True for admins and owners."""
        return ROLE_RANK[self.role] >= ROLE_RANK[minimum]

    @property
    def is_owner(self) -> bool:
        return self.role == MembershipRole.OWNER


class Invitation(BaseModel):
    """An emailed invite to join an org with a role.

    The token itself is never stored, only its SHA-256 hash (token_hash):
    whoever reads the database (a backup, a leaked dump, an admin) can't use
    a pending invitation. The plain token exists only in the email.
    """

    Role = MembershipRole

    organization = models.ForeignKey(
        Organization, on_delete=models.CASCADE, related_name="invitations"
    )
    email = models.EmailField()  # stored lowercased (services.create_invitation)
    role = models.CharField(max_length=20, choices=Role.choices)
    token_hash = models.CharField(max_length=64, unique=True)  # sha256 hex
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,  # the invite outlives its sender's account
        null=True,
        blank=True,
        related_name="+",  # no reverse accessor: user.invitation_set isn't useful
    )
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # One *pending* invite per (org, email). A partial unique index:
            # accepted invites (history) don't count, so the same address can
            # be invited again after leaving.
            models.UniqueConstraint(
                "organization",
                Lower("email"),
                condition=Q(accepted_at__isnull=True),
                name="organizations_invitation_one_pending",
                violation_error_message="This email already has a pending invitation.",
            ),
            # Owners are made by promotion, never by invitation.
            models.CheckConstraint(
                condition=Q(role__in=INVITABLE_ROLES),
                name="organizations_invitation_role_not_owner",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.email} → {self.organization} ({self.role})"
