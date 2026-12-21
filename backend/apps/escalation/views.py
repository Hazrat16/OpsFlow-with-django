from django.db.models import RestrictedError
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import viewsets

from apps.core.exceptions import Conflict
from apps.core.schema import COMMON_ERRORS, error
from apps.organizations.models import Membership
from apps.organizations.tenancy import OrgScopedMixin

from .models import EscalationPolicy
from .serializers import EscalationPolicySerializer

Role = Membership.Role
INVALID = {400: error("Invalid input; see error.details.")}


@extend_schema_view(
    list=extend_schema(
        responses={200: EscalationPolicySerializer(many=True), **COMMON_ERRORS}
    ),
    create=extend_schema(
        responses={201: EscalationPolicySerializer, **INVALID, **COMMON_ERRORS}
    ),
    retrieve=extend_schema(
        responses={200: EscalationPolicySerializer, **COMMON_ERRORS}
    ),
    partial_update=extend_schema(
        responses={200: EscalationPolicySerializer, **INVALID, **COMMON_ERRORS}
    ),
    destroy=extend_schema(
        responses={204: None, 409: error("Services use this policy."), **COMMON_ERRORS}
    ),
)
class EscalationPolicyViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    """/api/v1/orgs/<org>/escalation-policies/[<id>/]"""

    # rules + their targets in 1 extra query for the whole page.
    queryset = EscalationPolicy.objects.prefetch_related(
        "rules__target_user", "rules__target_schedule"
    )
    serializer_class = EscalationPolicySerializer
    read_role = Role.VIEWER
    write_role = Role.ADMIN
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    lookup_value_converter = "uuid"
    ordering = ["name"]

    def perform_create(self, serializer):
        serializer.save(organization=self.organization)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except RestrictedError as exc:
            raise Conflict("Services use this policy. Unlink them first.") from exc
