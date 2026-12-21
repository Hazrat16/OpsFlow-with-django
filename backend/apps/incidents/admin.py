from django.contrib import admin

from .models import Comment, Incident, IncidentEvent


class IncidentEventInline(admin.TabularInline):
    """The timeline, read-only: the audit log can't be edited from here."""

    model = IncidentEvent
    fields = ("created_at", "kind", "actor", "data")
    readonly_fields = fields
    extra = 0
    can_delete = False
    show_change_link = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("actor")


class CommentInline(admin.TabularInline):
    model = Comment
    fields = ("created_at", "author", "body")
    readonly_fields = ("created_at", "author")
    extra = 0

    def has_add_permission(self, request, obj=None):
        return False  # comments go through the API (it writes the event)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related("author")


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    """Staff tool. Creating incidents and changing their status only happen
    in apps/incidents/services.py (numbering, timeline events), so those
    fields are read-only here and there is no "Add incident" button."""

    list_display = (
        "number",
        "title",
        "organization",
        "service",
        "severity",
        "status",
        "assignee",
        "triggered_at",
    )
    list_display_links = ("number", "title")
    list_select_related = ("organization", "service", "assignee")
    list_filter = ("status", "severity")
    search_fields = ("title", "organization__name", "service__name")
    autocomplete_fields = ("service", "assignee")
    readonly_fields = (
        "organization",
        "number",
        "status",
        "created_by",
        "triggered_at",
        "acknowledged_at",
        "resolved_at",
        "created_at",
        "updated_at",
    )
    date_hierarchy = "triggered_at"
    inlines = [IncidentEventInline, CommentInline]

    def has_add_permission(self, request):
        return False
