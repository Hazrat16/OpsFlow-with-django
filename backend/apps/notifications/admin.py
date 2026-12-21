from django.contrib import admin

from .models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """Read-only: for checking what was sent to whom."""

    list_display = ("created_at", "recipient", "channel", "status", "message")
    list_filter = ("channel", "status")
    list_select_related = ("recipient",)
    search_fields = ("recipient__email", "idempotency_key")
    readonly_fields = [f.name for f in Notification._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
