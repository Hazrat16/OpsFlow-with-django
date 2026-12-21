"""Services API as a ModelViewSet.

The Step 3.1 version (two APIViews, ~70 lines) is in git:
    git show 2d65e19:backend/apps/services/views.py
ModelViewSet supplies list / create / retrieve / update / destroy; what's
here is only what is specific to this resource.
"""

from django.db.models import RestrictedError
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets

from apps.core.exceptions import Conflict
from apps.core.schema import COMMON_ERRORS, error
from apps.organizations.models import Membership
from apps.organizations.tenancy import OrgScopedMixin

from .filters import ServiceFilter
from .models import Service
from .serializers import ServiceSerializer

Role = Membership.Role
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
class ServiceViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    """/api/v1/orgs/<org_slug>/services/[<id>/]"""

    serializer_class = ServiceSerializer
    # OrgScopedMixin filters this to the URL's org (the tenant boundary),
    # resolves the caller's membership, and passes the org to the serializer.
    queryset = Service.objects.all()
    # RBAC (PLAN.md §3): everyone reads; admins and owners manage services.
    read_role = Role.VIEWER
    write_role = Role.ADMIN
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
