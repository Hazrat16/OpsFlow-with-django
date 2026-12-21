"""Incident JSON. Input and output use different serializers.

Output (IncidentSerializer) nests the service and the people, so a list row
can be shown without more requests. Input serializers only validate the
request body; the views pass the clean data to apps/incidents/services.py,
which does the writing. Status and timestamps are never input: they change
only through the acknowledge / resolve actions.
"""

from rest_framework import serializers

from apps.organizations.serializers import MemberUserSerializer
from apps.services.models import Service

from .models import Comment, Incident, IncidentEvent


class ServiceSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    slug = serializers.CharField()


class IncidentSerializer(serializers.ModelSerializer):
    service = ServiceSummarySerializer(read_only=True)
    assignee = MemberUserSerializer(read_only=True, allow_null=True)
    created_by = MemberUserSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Incident
        fields = [
            "id",
            "number",
            "title",
            "description",
            "severity",
            "status",
            "service",
            "assignee",
            "created_by",
            "triggered_at",
            "acknowledged_at",
            "resolved_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class OrgServiceField(serializers.PrimaryKeyRelatedField):
    """A service id, looked up only among the URL org's services. Another
    org's service id is "does not exist", exactly like a random UUID."""

    def get_queryset(self):
        return Service.objects.filter(organization=self.context["organization"])


class IncidentCreateSerializer(serializers.ModelSerializer):
    service = OrgServiceField()
    # Just the id here; services.create_incident checks it's a member who
    # may be assigned.
    assignee = serializers.UUIDField(required=False, allow_null=True)

    class Meta:
        model = Incident
        fields = ["service", "title", "description", "severity", "assignee"]


class IncidentUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Incident
        fields = ["title", "description", "severity"]


class AssignSerializer(serializers.Serializer):
    # Required, but may be null: {"assignee": null} unassigns. An empty body
    # is a 400, not an accidental unassign.
    assignee = serializers.UUIDField(allow_null=True)


class CommentSerializer(serializers.ModelSerializer):
    author = MemberUserSerializer(read_only=True, allow_null=True)
    body = serializers.CharField(max_length=10_000)  # blank is rejected by default

    class Meta:
        model = Comment
        fields = ["id", "author", "body", "created_at"]
        read_only_fields = ["id", "author", "created_at"]


class IncidentEventSerializer(serializers.ModelSerializer):
    actor = MemberUserSerializer(read_only=True, allow_null=True)

    class Meta:
        model = IncidentEvent
        fields = ["id", "kind", "actor", "data", "created_at"]
        read_only_fields = fields
