"""Services API as a ModelViewSet.

The Step 3.1 version (two APIViews, ~70 lines) is in git:
    git show 2d65e19:backend/apps/services/views.py
Same behaviour, same tests. What's left here is only what is specific to
this resource: which rows (get_queryset), where the org comes from, and
what happens on delete. ModelViewSet supplies the list / create / retrieve /
update / destroy plumbing.
"""

from functools import cached_property

from django.db.models import RestrictedError
from rest_framework import viewsets

from apps.core.exceptions import Conflict
from apps.organizations.selectors import get_org_for_member

from .models import Service
from .serializers import ServiceSerializer


class ServiceViewSet(viewsets.ModelViewSet):
    """/api/v1/orgs/<org_slug>/services/[<id>/]"""

    serializer_class = ServiceSerializer
    # No PUT: full replacement adds nothing over PATCH for this resource.
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    # Used by the router: <uuid:pk> in the URL, so "abc" is a 404 before
    # any view code runs (same as the <uuid:pk> path in Step 3.1).
    lookup_value_converter = "uuid"

    @cached_property
    def organization(self):
        # A view instance lives for exactly one request, so caching here
        # means one membership query per request, however often it's used.
        # self.kwargs holds the URL kwargs, including org_slug from the prefix.
        return get_org_for_member(self.kwargs["org_slug"], self.request.user)

    def get_queryset(self):
        # The tenant boundary. list() uses this, and so does get_object(),
        # which filters it by pk: a service from another org is a 404.
        return Service.objects.filter(organization=self.organization)

    def get_serializer_context(self):
        # Every serializer this view builds gets the org (validate_slug needs it).
        return {**super().get_serializer_context(), "organization": self.organization}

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
