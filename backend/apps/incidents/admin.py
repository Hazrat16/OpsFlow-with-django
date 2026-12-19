from django.contrib import admin

from .models import Incident


@admin.register(Incident)
class IncidentAdmin(admin.ModelAdmin):
    """Staff tool. Lifecycle changes will go through services.py in Phase 5;
    the DB constraints already reject inconsistent edits made here."""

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
    list_filter = ("status", "severity")
    search_fields = ("title", "organization__name", "service__name")
    autocomplete_fields = ("organization", "service", "assignee", "created_by")
    readonly_fields = ("created_at", "updated_at")
    date_hierarchy = "triggered_at"
