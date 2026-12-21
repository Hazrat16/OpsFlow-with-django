"""Incidents API. Thin: parse and validate, call services.py, serialize.

/api/v1/orgs/<org>/incidents/                      GET list, POST create
/api/v1/orgs/<org>/incidents/<number>/             GET, PATCH
/api/v1/orgs/<org>/incidents/<number>/acknowledge/ POST
/api/v1/orgs/<org>/incidents/<number>/resolve/     POST
/api/v1/orgs/<org>/incidents/<number>/assign/      POST {"assignee": id | null}
/api/v1/orgs/<org>/incidents/<number>/comments/    GET list, POST create
/api/v1/orgs/<org>/incidents/<number>/timeline/    GET list
/api/v1/orgs/<org>/analytics/summary/              GET

Incidents are addressed by their per-org number, not their UUID: the URL
people paste into chat is /incidents/42/. Numbers repeat across orgs, but
the queryset is already scoped to the URL's org, so that's unambiguous.
"""

from datetime import timedelta
from functools import cached_property
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import generics, mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.schema import COMMON_ERRORS, error
from apps.organizations.models import Membership
from apps.organizations.tenancy import OrgScopedMixin

from . import services
from .analytics import incident_summary
from .filters import IncidentFilter
from .models import Comment, Incident, IncidentEvent
from .serializers import (
    AssignSerializer,
    CommentSerializer,
    IncidentCreateSerializer,
    IncidentEventSerializer,
    IncidentSerializer,
    IncidentUpdateSerializer,
)

Role = Membership.Role
INVALID = {400: error("Invalid input; see error.details.")}
TRANSITION_ERRORS = {409: error("Not allowed in the incident's current status.")}
NUMBER = OpenApiParameter(
    "number", int, OpenApiParameter.PATH, description="Per-org incident number."
)


# -- incidents -----------------------------------------------------------------


@extend_schema_view(
    list=extend_schema(responses={200: IncidentSerializer(many=True), **COMMON_ERRORS}),
    create=extend_schema(
        request=IncidentCreateSerializer,
        responses={201: IncidentSerializer, **INVALID, **COMMON_ERRORS},
    ),
    retrieve=extend_schema(
        parameters=[NUMBER], responses={200: IncidentSerializer, **COMMON_ERRORS}
    ),
    partial_update=extend_schema(
        parameters=[NUMBER],
        request=IncidentUpdateSerializer,
        responses={200: IncidentSerializer, **INVALID, **COMMON_ERRORS},
    ),
    acknowledge=extend_schema(
        parameters=[NUMBER],
        request=None,
        responses={200: IncidentSerializer, **TRANSITION_ERRORS, **COMMON_ERRORS},
    ),
    resolve=extend_schema(
        parameters=[NUMBER],
        request=None,
        responses={200: IncidentSerializer, **TRANSITION_ERRORS, **COMMON_ERRORS},
    ),
    assign=extend_schema(
        parameters=[NUMBER],
        request=AssignSerializer,
        responses={
            200: IncidentSerializer,
            **INVALID,
            **TRANSITION_ERRORS,
            **COMMON_ERRORS,
        },
    ),
)
class IncidentViewSet(
    OrgScopedMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    # No DELETE: an incident is history. (Deleting the org deletes them.)
    http_method_names = ["get", "post", "patch", "head", "options"]
    # select_related: service, assignee and created_by come in the same
    # SELECT (JOINs), so a page of 50 incidents is 1 query, not 1 + 150.
    queryset = Incident.objects.select_related("service", "assignee", "created_by")
    serializer_class = IncidentSerializer
    read_role = Role.VIEWER
    write_role = Role.RESPONDER  # create, edit, ack, resolve, assign
    lookup_field = "number"
    lookup_value_converter = "int"

    filterset_class = IncidentFilter
    search_fields = ["title"]
    ordering_fields = ["triggered_at", "number", "severity"]
    # Newest first; matches the (organization, status, -triggered_at) index.
    ordering = ["-triggered_at"]

    def create(self, request, *args, **kwargs):
        data = self._validated(IncidentCreateSerializer)
        incident = services.create_incident(
            organization=self.organization,
            actor=request.user,
            assignee_id=data.pop("assignee", None),
            **data,
        )
        return self._respond(incident, status.HTTP_201_CREATED)

    def partial_update(self, request, *args, **kwargs):
        data = self._validated(IncidentUpdateSerializer, partial=True)
        incident = services.update_incident(
            incident=self.get_object(), actor=request.user, **data
        )
        return self._respond(incident)

    @action(detail=True, methods=["post"])
    def acknowledge(self, request, *args, **kwargs):
        incident = services.acknowledge_incident(
            incident=self.get_object(), actor=request.user
        )
        return self._respond(incident)

    @action(detail=True, methods=["post"])
    def resolve(self, request, *args, **kwargs):
        incident = services.resolve_incident(
            incident=self.get_object(), actor=request.user
        )
        return self._respond(incident)

    @action(detail=True, methods=["post"])
    def assign(self, request, *args, **kwargs):
        data = self._validated(AssignSerializer)
        incident = services.assign_incident(
            incident=self.get_object(), assignee_id=data["assignee"], actor=request.user
        )
        return self._respond(incident)

    def _validated(self, serializer_class, **kwargs) -> dict:
        serializer = serializer_class(
            data=self.request.data, context=self.get_serializer_context(), **kwargs
        )
        serializer.is_valid(raise_exception=True)
        return dict(serializer.validated_data)

    def _respond(self, incident, status_code=status.HTTP_200_OK) -> Response:
        return Response(IncidentSerializer(incident).data, status=status_code)


# -- comments and timeline (children of one incident) ----------------------------


class IncidentChildMixin(OrgScopedMixin):
    """For /incidents/<number>/<child>/: tenant-scoped through the incident."""

    organization_field = "incident__organization"
    ordering = ["created_at"]  # oldest first, like a conversation

    @cached_property
    def incident(self) -> Incident:
        # Scoped to the URL's org, so another org's number is a 404.
        return get_object_or_404(
            Incident,
            organization=self.organization,
            number=self.kwargs["incident_number"],
        )

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.is_schema_generation:
            return queryset
        return queryset.filter(incident=self.incident)


@extend_schema_view(
    get=extend_schema(responses={200: CommentSerializer(many=True), **COMMON_ERRORS}),
    post=extend_schema(responses={201: CommentSerializer, **INVALID, **COMMON_ERRORS}),
)
class CommentListCreateView(IncidentChildMixin, generics.ListCreateAPIView):
    queryset = Comment.objects.select_related("author")
    serializer_class = CommentSerializer
    read_role = Role.VIEWER
    write_role = Role.RESPONDER

    def perform_create(self, serializer):
        # perform_create must leave the saved object on serializer.instance:
        # create() serializes that for the response.
        serializer.instance = services.add_comment(
            incident=self.incident,
            author=self.request.user,
            body=serializer.validated_data["body"],
        )


@extend_schema_view(
    get=extend_schema(
        responses={200: IncidentEventSerializer(many=True), **COMMON_ERRORS}
    ),
)
class TimelineView(IncidentChildMixin, generics.ListAPIView):
    queryset = IncidentEvent.objects.select_related("actor")
    serializer_class = IncidentEventSerializer
    read_role = Role.VIEWER
    # There are no write methods. The role check runs before DRF looks for a
    # handler, so with the default write_role a responder's POST would be a
    # 403 ("you may not") instead of the truthful 405 ("nobody can").
    write_role = Role.VIEWER


# -- analytics -------------------------------------------------------------------

MAX_RANGE = timedelta(days=366)
DEFAULT_RANGE = timedelta(days=30)


class AnalyticsQuerySerializer(serializers.Serializer):
    since = serializers.DateTimeField(
        required=False, help_text="Default: until − 30 days."
    )
    until = serializers.DateTimeField(required=False, help_text="Default: now.")
    tz = serializers.CharField(
        required=False, default="UTC", help_text="IANA timezone for daily buckets."
    )

    def validate_tz(self, value):
        try:
            return ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError):
            raise serializers.ValidationError("Unknown timezone.") from None

    def validate(self, attrs):
        until = attrs.get("until") or timezone.now()
        since = attrs.get("since") or until - DEFAULT_RANGE
        if since >= until:
            raise serializers.ValidationError({"since": "Must be before until."})
        if until - since > MAX_RANGE:
            raise serializers.ValidationError(
                {"since": "The range can be at most 366 days."}
            )
        return {**attrs, "since": since, "until": until}


class ServiceCountSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    slug = serializers.CharField()
    count = serializers.IntegerField()
    open = serializers.IntegerField()


class DayCountSerializer(serializers.Serializer):
    date = serializers.DateField()
    count = serializers.IntegerField()


class AnalyticsSummarySerializer(serializers.Serializer):
    since = serializers.DateTimeField()
    until = serializers.DateTimeField()
    total = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())
    by_severity = serializers.DictField(child=serializers.IntegerField())
    mtta_seconds = serializers.FloatField(allow_null=True)
    mttr_seconds = serializers.FloatField(allow_null=True)
    by_service = ServiceCountSerializer(many=True)
    daily = DayCountSerializer(many=True)


class AnalyticsSummaryView(OrgScopedMixin, generics.GenericAPIView):
    """Counts, MTTA and MTTR for incidents triggered in [since, until)."""

    read_role = Role.VIEWER
    serializer_class = AnalyticsSummarySerializer

    @extend_schema(
        parameters=[AnalyticsQuerySerializer],
        responses={200: AnalyticsSummarySerializer, **INVALID, **COMMON_ERRORS},
    )
    def get(self, request, *args, **kwargs):
        query = AnalyticsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        summary = incident_summary(self.organization, **query.validated_data)
        return Response(AnalyticsSummarySerializer(summary).data)
