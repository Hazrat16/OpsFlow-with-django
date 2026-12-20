from django.contrib import admin
from django.urls import include, path

# Version in the URL: a breaking change becomes /api/v2/ while v1 keeps working.
api_v1 = [
    path("orgs/<slug:org_slug>/services/", include("apps.services.urls")),
]

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include(api_v1)),
]
