from django.urls import include, path
from rest_framework.routers import SimpleRouter

from . import views

# Mounted under /api/v1/orgs/<slug:org_slug>/schedules/
schedules = SimpleRouter(use_regex_path=False)
schedules.register("", views.ScheduleViewSet, basename="schedule")
overrides = SimpleRouter(use_regex_path=False)
overrides.register("", views.ScheduleOverrideViewSet, basename="schedule-override")

urlpatterns = [
    path("<uuid:schedule_pk>/overrides/", include(overrides.urls)),
    *schedules.urls,
]
