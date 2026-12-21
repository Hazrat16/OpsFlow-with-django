from django.contrib import admin
from django.db.models import Count

from .models import Invitation, Membership, Organization


class MembershipInline(admin.TabularInline):
    """Members of an org: change roles or remove members here.

    Add new members from the Membership admin instead. An editable `user`
    widget (select or autocomplete) costs one query per row to render the
    selected user, so a 500-member org would need 500+ queries. Read-only
    fields come from the JOINed queryset below, so the page costs the same
    number of queries no matter how many members the org has.
    """

    model = Membership
    extra = 0
    fields = ("user", "role", "created_at")
    readonly_fields = ("user", "created_at")
    show_change_link = True

    def has_add_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        # Each row renders its user and (in its __str__ heading) its organization.
        return super().get_queryset(request).select_related("user", "organization")


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "member_count", "created_at")
    search_fields = ("name", "slug")
    # Fills the slug from the name as you type.
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("created_at", "updated_at")
    inlines = (MembershipInline,)

    def get_queryset(self, request):
        # One COUNT per page via GROUP BY, instead of one COUNT query per row.
        return (
            super().get_queryset(request).annotate(_member_count=Count("memberships"))
        )

    @admin.display(description="Members", ordering="_member_count")
    def member_count(self, obj):
        return obj._member_count


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = ("user", "organization", "role", "created_at")
    list_filter = ("role",)
    search_fields = ("user__email", "organization__name", "organization__slug")
    # No list_select_related needed: when it's unset, the changelist already
    # JOINs every ForeignKey that appears in list_display.
    autocomplete_fields = ("user", "organization")
    readonly_fields = ("created_at", "updated_at")


@admin.register(Invitation)
class InvitationAdmin(admin.ModelAdmin):
    """Read-only view of invitations. Create them through the API: the
    plain token exists only in the email, so an invite made here couldn't
    be sent."""

    list_display = ("email", "organization", "role", "expires_at", "accepted_at")
    list_filter = ("role",)
    search_fields = ("email", "organization__name")
    # token_hash is safe to show (it can't be reversed), but there's no use for it.
    exclude = ("token_hash",)
    readonly_fields = (
        "organization",
        "email",
        "role",
        "invited_by",
        "expires_at",
        "accepted_at",
    )

    def has_add_permission(self, request):
        return False
