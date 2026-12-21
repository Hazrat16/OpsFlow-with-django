from functools import cached_property

from django.db.models import Prefetch, RestrictedError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.exceptions import Conflict
from apps.core.schema import COMMON_ERRORS, error
from apps.organizations.models import Membership
from apps.organizations.tenancy import OrgScopedMixin

from .models import RotationMember, Schedule, ScheduleOverride
from .oncall import on_call_at
from .serializers import (
    OnCallQuerySerializer,
    OnCallSerializer,
    ScheduleOverrideSerializer,
    ScheduleSerializer,
)

Role = Membership.Role
INVALID = {400: error("Invalid input; see error.details.")}


@extend_schema_view(
    list=extend_schema(responses={200: ScheduleSerializer(many=True), **COMMON_ERRORS}),
    create=extend_schema(
        responses={201: ScheduleSerializer, **INVALID, **COMMON_ERRORS}
    ),
    retrieve=extend_schema(responses={200: ScheduleSerializer, **COMMON_ERRORS}),
    partial_update=extend_schema(
        responses={200: ScheduleSerializer, **INVALID, **COMMON_ERRORS}
    ),
    destroy=extend_schema(
        responses={
            204: None,
            409: error("An escalation policy uses this schedule."),
            **COMMON_ERRORS,
        }
    ),
    on_call=extend_schema(
        parameters=[OnCallQuerySerializer],
        responses={200: OnCallSerializer, **INVALID, **COMMON_ERRORS},
    ),
)
class ScheduleViewSet(OrgScopedMixin, viewsets.ModelViewSet):
    """/api/v1/orgs/<org>/schedules/[<id>/[on-call/]]"""

    queryset = Schedule.objects.all()
    serializer_class = ScheduleSerializer
    read_role = Role.VIEWER
    write_role = Role.ADMIN
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    lookup_value_converter = "uuid"
    ordering = ["name"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.is_schema_generation:
            return queryset
        # One extra query for every schedule's rotation on the page (not one
        # per schedule). Prefetch() lets us filter it: current members only.
        return queryset.prefetch_related(
            Prefetch(
                "rotation",
                queryset=RotationMember.objects.filter(
                    user__memberships__organization=self.organization
                )
                .select_related("user")
                .order_by("position"),
                to_attr="current_rotation_rows",
            )
        )

    def perform_create(self, serializer):
        serializer.save(organization=self.organization)

    def perform_destroy(self, instance):
        try:
            instance.delete()
        except RestrictedError as exc:
            raise Conflict("An escalation policy uses this schedule.") from exc

    @action(detail=True, methods=["get"], url_path="on-call", url_name="on-call")
    def on_call(self, request, *args, **kwargs):
        query = OnCallQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        at = query.validated_data.get("at") or timezone.now()
        result = on_call_at(self.get_object(), at)
        return Response(OnCallSerializer({**result.__dict__, "at": at}).data)


@extend_schema_view(
    list=extend_schema(
        responses={200: ScheduleOverrideSerializer(many=True), **COMMON_ERRORS}
    ),
    create=extend_schema(
        responses={201: ScheduleOverrideSerializer, **INVALID, **COMMON_ERRORS}
    ),
    destroy=extend_schema(responses={204: None, **COMMON_ERRORS}),
)
class ScheduleOverrideViewSet(
    OrgScopedMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """/api/v1/orgs/<org>/schedules/<schedule_id>/overrides/[<id>/]"""

    queryset = ScheduleOverride.objects.select_related("user")
    serializer_class = ScheduleOverrideSerializer
    organization_field = "schedule__organization"
    read_role = Role.VIEWER
    write_role = Role.ADMIN
    lookup_value_converter = "uuid"
    ordering = ["start"]

    @cached_property
    def schedule(self) -> Schedule:
        # By org and id: another org's schedule id is a 404.
        return get_object_or_404(
            Schedule, organization=self.organization, pk=self.kwargs["schedule_pk"]
        )

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.is_schema_generation:
            return queryset
        return queryset.filter(schedule=self.schedule)

    def perform_create(self, serializer):
        serializer.save(schedule=self.schedule)
