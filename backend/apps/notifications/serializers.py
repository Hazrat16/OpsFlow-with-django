from rest_framework import serializers

from .models import Notification


class NotificationIncidentSerializer(serializers.Serializer):
    number = serializers.IntegerField()
    title = serializers.CharField()
    status = serializers.CharField()


class NotificationSerializer(serializers.ModelSerializer):
    incident = NotificationIncidentSerializer(read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "message", "incident", "read_at", "created_at"]
        read_only_fields = fields


class ReadAllSerializer(serializers.Serializer):
    marked = serializers.IntegerField(help_text="How many were unread.")
