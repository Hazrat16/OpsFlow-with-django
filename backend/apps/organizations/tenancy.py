"""The tenant boundary for every endpoint under /api/v1/orgs/<org_slug>/.

    class ServiceViewSet(OrgScopedMixin, viewsets.ModelViewSet):
        queryset = Service.objects.all()   # filtered to the URL's org here
        write_role = Role.ADMIN            # who may POST/PATCH/DELETE

What it guarantees, for every view that uses it:
  * not logged in                     → 401
  * not a member of <org_slug>        → 404 (never reveals the org exists)
  * member, but role below required   → 403
  * an object id from another org     → 404 (get_queryset is scoped)
"""

from functools import cached_property

from django.shortcuts import get_object_or_404
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated

from .models import Membership, Organization

Role = Membership.Role


class HasOrgRole(BasePermission):
    """Allows the request if the user's role is at least the view's
    required role for this HTTP method (view.get_required_role())."""

    message = "Your role in this organization doesn't allow this."

    def has_permission(self, request, view) -> bool:
        # view.membership raises Http404 for non-members: 404, not 403.
        return view.membership.has_role(view.get_required_role())


class OrgScopedMixin:
    # Order matters: IsAuthenticated first, so an anonymous request is a 401
    # before HasOrgRole looks for a membership (which would be a 404).
    permission_classes = [IsAuthenticated, HasOrgRole]

    read_role: str = Role.VIEWER  # GET / HEAD / OPTIONS
    write_role: str = Role.ADMIN  # POST / PATCH / PUT / DELETE
    method_roles: dict[str, str] = {}  # per-method overrides, e.g. {"DELETE": OWNER}
    # The lookup from the queryset's model to its org. Models without their
    # own organization column go through a parent: "incident__organization".
    organization_field: str = "organization"

    def get_required_role(self) -> str:
        method = self.request.method
        if method in self.method_roles:
            return self.method_roles[method]
        return self.read_role if method in SAFE_METHODS else self.write_role

    @cached_property
    def membership(self) -> Membership:
        # One query: membership JOIN organization, via the unique
        # (organization, user) index. Cached for the rest of the request.
        return get_object_or_404(
            Membership.objects.select_related("organization", "user"),
            organization__slug=self.kwargs["org_slug"],
            user=self.request.user,
        )

    @property
    def organization(self) -> Organization:
        return self.membership.organization

    @property
    def is_schema_generation(self) -> bool:
        # drf-spectacular builds views with no real request to read the
        # queryset's model; there's no org then.
        return getattr(self, "swagger_fake_view", False)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.is_schema_generation:
            return queryset.none()
        # The tenant filter. Lists and get_object() both read from here.
        return queryset.filter(**{self.organization_field: self.organization})

    def get_serializer_context(self):
        context = super().get_serializer_context()
        if not self.is_schema_generation:
            context["organization"] = self.organization
        return context
