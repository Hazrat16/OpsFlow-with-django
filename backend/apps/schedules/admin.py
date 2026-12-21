from django.contrib import admin

from .models import RotationMember, Schedule, ScheduleOverride


class RotationMemberInline(admin.TabularInline):
    model = RotationMember
    extra = 0
    autocomplete_fields = ("user",)


@admin.register(Schedule)
class ScheduleAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "timezone", "shift_days", "handoff_time")
    list_select_related = ("organization",)
    search_fields = ("name", "organization__name")
    autocomplete_fields = ("organization",)
    inlines = [RotationMemberInline]


@admin.register(ScheduleOverride)
class ScheduleOverrideAdmin(admin.ModelAdmin):
    list_display = ("schedule", "user", "start", "end")
    list_select_related = ("schedule", "user")
    autocomplete_fields = ("schedule", "user")
