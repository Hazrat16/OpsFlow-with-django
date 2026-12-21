"""Organizations, members, invitations (Phase 4.2–4.5).

GET|POST          /api/v1/orgs/                          my orgs / create one
GET|PATCH|DELETE  /api/v1/orgs/<org>/                    viewer | admin | owner
GET               /api/v1/orgs/<org>/members/            viewer
PATCH|DELETE      /api/v1/orgs/<org>/members/<id>/       admin (anyone may leave)
GET|POST          /api/v1/orgs/<org>/invitations/        admin
DELETE            /api/v1/orgs/<org>/invitations/<id>/   admin (revoke)
POST              /api/v1/invitations/accept/            any logged-in user
"""

from django.db.models import F
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework import generics, mixins, status, viewsets
from rest_framework.response import Response

from apps.accounts.serializers import MembershipSummarySerializer
from apps.core.schema import COMMON_ERRORS, error

from . import services
from .models import Invitation, Membership, Organization
from .serializers import (
    AcceptInvitationSerializer,
    InvitationSerializer,
    MembershipSerializer,
    OrganizationSerializer,
)
from .tenancy import OrgScopedMixin

Role = Membership.Role
INVALID = {400: error("Invalid input; see error.details.")}
FORBIDDEN = {403: error("Not logged in, or your role doesn't allow this.")}
LAST_OWNER = {409: error("This would leave the organization without an owner.")}


class OrganizationListCreateView(generics.ListCreateAPIView):
    serializer_class = OrganizationSerializer
    ordering = ["name"]
    ordering_fields = ["name", "created_at"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):  # schema generation
            return Organization.objects.none()
        # One row per org I belong to, with my role in it. annotate() after
        # filter() on the same multi-valued relation reuses the filter's
        # JOIN, so my_role is *my* membership's role, not some member's.
        return Organization.objects.filter(
            memberships__user=self.request.user
        ).annotate(my_role=F("memberships__role"))

    def perform_create(self, serializer):
        data = serializer.validated_data
        organization = services.create_organization(
            name=data["name"], slug=data["slug"], owner=self.request.user
        )
        organization.my_role = Role.OWNER
        serializer.instance = organization  # so the response is this org


@extend_schema_view(
    get=extend_schema(responses={200: OrganizationSerializer, **COMMON_ERRORS}),
    patch=extend_schema(
        responses={200: OrganizationSerializer, **INVALID, **FORBIDDEN, **COMMON_ERRORS}
    ),
    delete=extend_schema(responses={204: None, **FORBIDDEN, **COMMON_ERRORS}),
)
class OrganizationDetailView(OrgScopedMixin, generics.RetrieveUpdateDestroyAPIView):
    serializer_class = OrganizationSerializer
    queryset = Organization.objects.all()
    http_method_names = ["get", "patch", "delete", "head", "options"]
    write_role = Role.ADMIN
    # Deleting an org deletes everything in it (services, incidents, ...).
    method_roles = {"DELETE": Role.OWNER}

    def get_queryset(self):
        if self.is_schema_generation:
            return Organization.objects.none()
        return Organization.objects.filter(pk=self.organization.pk)

    def get_object(self):
        organization = self.organization  # already loaded with the membership
        organization.my_role = self.membership.role
        return organization


@extend_schema_view(
    list=extend_schema(
        responses={200: MembershipSerializer(many=True), **COMMON_ERRORS}
    ),
    partial_update=extend_schema(
        responses={
            200: MembershipSerializer,
            **INVALID,
            **FORBIDDEN,
            **LAST_OWNER,
            **COMMON_ERRORS,
        }
    ),
    destroy=extend_schema(
        responses={204: None, **FORBIDDEN, **LAST_OWNER, **COMMON_ERRORS}
    ),
)
class MembershipViewSet(
    OrgScopedMixin,
    mixins.ListModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = MembershipSerializer
    queryset = Membership.objects.select_related("user", "organization")
    http_method_names = ["get", "patch", "delete", "head", "options"]
    lookup_value_converter = "uuid"
    ordering = ["created_at"]
    write_role = Role.ADMIN
    # Any member may DELETE their own membership (leave the org);
    # services.remove_member requires admin for removing someone else.
    method_roles = {"DELETE": Role.VIEWER}

    def perform_update(self, serializer):
        if "role" in serializer.validated_data:
            services.change_role(
                membership=serializer.instance,
                role=serializer.validated_data["role"],
                actor=self.membership,
            )

    def perform_destroy(self, instance):
        services.remove_member(membership=instance, actor=self.membership)


@extend_schema_view(
    list=extend_schema(responses={200: InvitationSerializer(many=True), **FORBIDDEN}),
    create=extend_schema(
        responses={201: InvitationSerializer, **INVALID, **FORBIDDEN, **COMMON_ERRORS}
    ),
    destroy=extend_schema(responses={204: None, **FORBIDDEN, **COMMON_ERRORS}),
)
class InvitationViewSet(
    OrgScopedMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Pending invitations. DELETE revokes one (its link stops working)."""

    serializer_class = InvitationSerializer
    queryset = Invitation.objects.filter(accepted_at__isnull=True).select_related(
        "invited_by"
    )
    lookup_value_converter = "uuid"
    # Who's been invited is admin business, like inviting itself.
    read_role = Role.ADMIN
    write_role = Role.ADMIN

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = services.create_invitation(
            organization=self.organization,
            email=data["email"],
            role=data["role"],
            invited_by=self.request.user,
        )


class AcceptInvitationView(generics.GenericAPIView):
    serializer_class = AcceptInvitationSerializer
    throttle_scope = "auth"

    @extend_schema(
        responses={
            201: MembershipSummarySerializer,
            403: error("The invitation is for a different email address."),
            404: error("No invitation with this token (or it was revoked)."),
            409: error("Already used, or you're already a member."),
            410: error("Expired."),
        }
    )
    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = services.accept_invitation(
            token=serializer.validated_data["token"], user=request.user
        )
        return Response(
            MembershipSummarySerializer(membership).data, status=status.HTTP_201_CREATED
        )
