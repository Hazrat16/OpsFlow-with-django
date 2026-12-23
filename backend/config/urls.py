from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.accounts.views import MeView
from apps.organizations.views import AcceptInvitationView

# Version in the URL: a breaking change becomes /api/v2/ while v1 keeps working.
api_v1 = [
    path("auth/", include("apps.accounts.urls")),
    path("me/", MeView.as_view(), name="me"),
    # Everything tenant-owned lives under orgs/<org_slug>/ (see that urls.py).
    path("orgs/", include("apps.organizations.urls")),
    path(
        "invitations/accept/",
        AcceptInvitationView.as_view(),
        name="invitation-accept",
    ),
]

urlpatterns = [
    path(settings.ADMIN_URL, admin.site.urls),
    path("api/v1/", include(api_v1)),
    # OpenAPI 3 schema (YAML; ?format=json for JSON) and Swagger UI over it.
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]
