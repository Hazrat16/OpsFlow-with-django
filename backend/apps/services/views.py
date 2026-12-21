"""Services API as a ModelViewSet.

The Step 3.1 version (two APIViews, ~70 lines) is in git:
    git show 2d65e19:backend/apps/services/views.py
ModelViewSet supplies list / create / retrieve / update / destroy; what's
here is only what is specific to this resource.
"""

from functools import cached_property

from django.db.models import RestrictedError
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets

from apps.core.exceptions import Conflict
from apps.core.schema import COMMON_ERRORS, error
from apps.organizations.selectors import get_org_for_member

from .filters import ServiceFilter
from .models import Service
from .serializers import ServiceSerializer

INVALID = {400: error("Invalid input; see error.details.")}


# Documentation only: adds the error responses DRF can't infer from the code.
@extend_schema_view(
    list=extend_schema(responses={200: ServiceSerializer(many=True), **COMMON_ERRORS}),
    create=extend_schema(
        responses={201: ServiceSerializer, **INVALID, **COMMON_ERRORS}
    ),
    retrieve=extend_schema(responses={200: ServiceSerializer, **COMMON_ERRORS}),
    partial_update=extend_schema(
        responses={200: ServiceSerializer, **INVALID, **COMMON_ERRORS}
    ),
    destroy=extend_schema(
        responses={
            204: None,
            409: error("The service has incidents; deactivate it instead."),
            **COMMON_ERRORS,
        }
    ),
)
class ServiceViewSet(viewsets.ModelViewSet):
    """/api/v1/orgs/<org_slug>/services/[<id>/]"""

    serializer_class = ServiceSerializer
    # No PUT: full replacement adds nothing over PATCH for this resource.
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    # Used by the router: <uuid:pk> in the URL, so "abc" is a 404 before
    # any view code runs.
    lookup_value_converter = "uuid"

    # Filtering (the backends are in REST_FRAMEWORK; each one acts only
    # on what the view declares here):
    filterset_class = ServiceFilter  # ?is_active=true
    search_fields = ["name", "slug"]  # ?search=pay  (icontains, OR-ed)
    ordering_fields = ["name", "created_at"]  # ?ordering=-created_at
    ordering = ["name"]  # default; "id" is appended (core.filters)

    @cached_property
    def organization(self):
        # A view instance lives for exactly one request, so caching here
        # means one membership query per request, however often it's used.
        # self.kwargs holds the URL kwargs, including org_slug from the prefix.
        return get_org_for_member(self.kwargs["org_slug"], self.request.user)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            # drf-spectacular calls this while generating the schema, with no
            # real request or org; it only needs the model.
            return Service.objects.none()
        # The tenant boundary. list() uses this, and so does get_object(),
        # which filters it by pk: a service from another org is a 404.
        return Service.objects.filter(organization=self.organization)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not getattr(self, "swagger_fake_view", False):
            context["organization"] = self.organization  # validate() needs it
        return context

    def perform_create(self, serializer):
        # Hook called by create() after validation: the org comes from the URL.
        serializer.save(organization=self.organization)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except RestrictedError as exc:
            # Incident.service is on_delete=RESTRICT (ADR 014).
            raise Conflict(
                "This service has incidents. Deactivate it instead."
            ) from exc
