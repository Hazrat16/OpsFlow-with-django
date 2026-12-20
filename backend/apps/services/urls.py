from django.urls import path

from . import views

# Mounted under /api/v1/orgs/<slug:org_slug>/services/ (see config/urls.py),
# so every view receives `org_slug` as a keyword argument.
urlpatterns = [
    path("", views.ServiceListCreateView.as_view(), name="service-list"),
    path("<uuid:pk>/", views.ServiceDetailView.as_view(), name="service-detail"),
]
