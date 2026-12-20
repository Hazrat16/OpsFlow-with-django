"""Services API, written with plain APIView on purpose.

Every step is visible here: find the org, query, validate, save, choose the
status code. Step 3.2 replaces these two classes with a ModelViewSet; compare
the two to see exactly what a ViewSet does for you.
"""

from django.db.models import RestrictedError
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.organizations.selectors import get_org_for_member

from .models import Service
from .serializers import ServiceSerializer


class ServiceListCreateView(APIView):
    """GET  /api/v1/orgs/<org_slug>/services/   list the org's services
    POST /api/v1/orgs/<org_slug>/services/   create one"""

    # permission_classes isn't set, so REST_FRAMEWORK's default applies:
    # IsAuthenticated. DRF checks it before calling get()/post().

    def get(self, request, org_slug):
        org = get_org_for_member(org_slug, request.user)
        services = Service.objects.filter(organization=org)  # Meta.ordering: name
        serializer = ServiceSerializer(services, many=True)  # many=True: a list
        return Response(serializer.data)

    def post(self, request, org_slug):
        org = get_org_for_member(org_slug, request.user)
        serializer = ServiceSerializer(data=request.data, context={"organization": org})
        # raise_exception=True: invalid input → DRF returns 400 with the errors.
        serializer.is_valid(raise_exception=True)
        # Extra kwargs to save() are set on the instance: the org from the URL.
        serializer.save(organization=org)
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class ServiceDetailView(APIView):
    """GET / PATCH / DELETE  /api/v1/orgs/<org_slug>/services/<id>/"""

    def get_object(self, request, org_slug, pk):
        org = get_org_for_member(org_slug, request.user)
        # Filtering on BOTH org and pk: a service id from another org is a
        # 404 here, even if you know its UUID.
        return get_object_or_404(Service, organization=org, pk=pk)

    def get(self, request, org_slug, pk):
        service = self.get_object(request, org_slug, pk)
        return Response(ServiceSerializer(service).data)

    def patch(self, request, org_slug, pk):
        service = self.get_object(request, org_slug, pk)
        serializer = ServiceSerializer(
            service,
            data=request.data,
            partial=True,  # PATCH: only the fields sent are required
            context={"organization": service.organization},
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    def delete(self, request, org_slug, pk):
        service = self.get_object(request, org_slug, pk)
        try:
            service.delete()
        except RestrictedError:
            # Incident.service is on_delete=RESTRICT (ADR 014).
            return Response(
                {"detail": "This service has incidents. Deactivate it instead."},
                status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)
