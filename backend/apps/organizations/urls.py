from django.urls import include, path
from rest_framework.routers import SimpleRouter

from apps.incidents.views import AnalyticsSummaryView
from apps.realtime.views import WebSocketTicketView

from . import views

members = SimpleRouter(use_regex_path=False)
members.register("", views.MembershipViewSet, basename="member")
invitations = SimpleRouter(use_regex_path=False)
invitations.register("", views.InvitationViewSet, basename="invitation")

# Mounted under /api/v1/orgs/
urlpatterns = [
    path("", views.OrganizationListCreateView.as_view(), name="organization-list"),
    path(
        "<slug:org_slug>/",
        views.OrganizationDetailView.as_view(),
        name="organization-detail",
    ),
    path("<slug:org_slug>/members/", include(members.urls)),
    path("<slug:org_slug>/invitations/", include(invitations.urls)),
    path("<slug:org_slug>/services/", include("apps.services.urls")),
    path("<slug:org_slug>/incidents/", include("apps.incidents.urls")),
    path("<slug:org_slug>/schedules/", include("apps.schedules.urls")),
    path("<slug:org_slug>/escalation-policies/", include("apps.escalation.urls")),
    path("<slug:org_slug>/notifications/", include("apps.notifications.urls")),
    path("<slug:org_slug>/ws-ticket/", WebSocketTicketView.as_view(), name="ws-ticket"),
    path(
        "<slug:org_slug>/analytics/summary/",
        AnalyticsSummaryView.as_view(),
        name="analytics-summary",
    ),
]
