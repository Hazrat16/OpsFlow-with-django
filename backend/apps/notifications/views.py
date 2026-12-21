from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.schema import COMMON_ERRORS
from apps.organizations.models import Membership
from apps.organizations.tenancy import OrgScopedMixin

from .filters import NotificationFilter
from .models import Notification
from .serializers import NotificationSerializer, ReadAllSerializer

Role = Membership.Role


@extend_schema_view(
    list=extend_schema(
        responses={200: NotificationSerializer(many=True), **COMMON_ERRORS}
    ),
    read=extend_schema(
        request=None, responses={200: NotificationSerializer, **COMMON_ERRORS}
    ),
    read_all=extend_schema(
        request=None, responses={200: ReadAllSerializer, **COMMON_ERRORS}
    ),
)
class NotificationViewSet(
    OrgScopedMixin, mixins.ListModelMixin, viewsets.GenericViewSet
):
    """/api/v1/orgs/<org>/notifications/   my in-app inbox in this org.

    Everyone (viewer+) has an inbox and may mark their own notifications as
    read, so writes need no more than viewer. Someone else's notification id
    is a 404, like another org's.
    """

    queryset = Notification.objects.filter(channel=Notification.Channel.IN_APP)
    serializer_class = NotificationSerializer
    read_role = Role.VIEWER
    write_role = Role.VIEWER
    lookup_value_converter = "uuid"
    filterset_class = NotificationFilter  # ?unread=true
    ordering = ["-created_at"]

    def get_queryset(self):
        queryset = super().get_queryset()  # this org
        if self.is_schema_generation:
            return queryset
        return queryset.filter(recipient=self.request.user).select_related("incident")

    @action(detail=True, methods=["post"])
    def read(self, request, *args, **kwargs):
        notification = self.get_object()
        if notification.read_at is None:  # reading twice keeps the first time
            notification.read_at = timezone.now()
            notification.save(update_fields=["read_at", "updated_at"])
        return Response(NotificationSerializer(notification).data)

    @action(detail=False, methods=["post"], url_path="read-all", url_name="read-all")
    def read_all(self, request, *args, **kwargs):
        # One UPDATE ... WHERE read_at IS NULL, not a loop of saves.
        marked = (
            self.get_queryset()
            .filter(read_at__isnull=True)
            .update(read_at=timezone.now(), updated_at=timezone.now())
        )
        return Response({"marked": marked})
