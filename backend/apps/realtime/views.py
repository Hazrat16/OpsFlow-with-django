from drf_spectacular.utils import extend_schema
from rest_framework import generics, serializers, status
from rest_framework.response import Response

from apps.core.schema import COMMON_ERRORS, error
from apps.organizations.models import Membership
from apps.organizations.tenancy import OrgScopedMixin

from .tickets import issue_ticket


class WebSocketTicketSerializer(serializers.Serializer):
    ticket = serializers.CharField(
        help_text="Pass as ?ticket= when connecting. Single use."
    )
    expires_at = serializers.DateTimeField()
    path = serializers.CharField(help_text="The WebSocket path to connect to.")


class WebSocketTicketView(OrgScopedMixin, generics.GenericAPIView):
    """POST /api/v1/orgs/<org>/ws-ticket/ → a ticket for ws://.../ws/orgs/<org>/.

    The client asks for a new ticket for every (re)connection."""

    serializer_class = WebSocketTicketSerializer
    read_role = Membership.Role.VIEWER
    write_role = Membership.Role.VIEWER  # anyone who can read incidents can watch them
    throttle_scope = "ws_ticket"

    @extend_schema(
        request=None,
        responses={
            201: WebSocketTicketSerializer,
            429: error("Too many tickets."),
            **COMMON_ERRORS,
        },
    )
    def post(self, request, *args, **kwargs):
        token, ticket = issue_ticket(user=request.user, organization=self.organization)
        data = {
            "ticket": token,
            "expires_at": ticket.expires_at,
            "path": f"/ws/orgs/{self.organization.slug}/",
        }
        return Response(
            WebSocketTicketSerializer(data).data, status=status.HTTP_201_CREATED
        )
