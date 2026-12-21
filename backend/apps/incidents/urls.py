from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

# Mounted under /api/v1/orgs/<slug:org_slug>/incidents/.
# The router makes list/detail (<int:number>/) and one URL per @action:
# incident-acknowledge, incident-resolve, incident-assign.
router = SimpleRouter(use_regex_path=False)
router.register("", views.IncidentViewSet, basename="incident")

urlpatterns = [
    path(
        "<int:incident_number>/comments/",
        views.CommentListCreateView.as_view(),
        name="incident-comments",
    ),
    path(
        "<int:incident_number>/timeline/",
        views.TimelineView.as_view(),
        name="incident-timeline",
    ),
    *router.urls,
]
