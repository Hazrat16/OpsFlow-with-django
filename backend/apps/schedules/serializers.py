from django.db import transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.organizations.serializers import MemberUserSerializer
from apps.organizations.services import require_responders

from .models import RotationMember, Schedule, ScheduleOverride, validate_timezone
from .oncall import current_rotation


class ScheduleSerializer(serializers.ModelSerializer):
    """The rotation is part of the schedule: sent as an ordered list of user
    ids, replaced as a whole. Reordering is sending a new list."""

    # Output: who, in order. Input: rotation_user_ids (write-only).
    rotation = serializers.SerializerMethodField()
    rotation_user_ids = serializers.ListField(
        child=serializers.UUIDField(), write_only=True, required=False, max_length=100
    )

    class Meta:
        model = Schedule
        fields = [
            "id",
            "name",
            "timezone",
            "rotation_start",
            "handoff_time",
            "shift_days",
            "rotation",
            "rotation_user_ids",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]
        extra_kwargs = {
            "timezone": {"validators": [validate_timezone]},
            "shift_days": {"min_value": 1, "max_value": 365},
        }

    @extend_schema_field(MemberUserSerializer(many=True))
    def get_rotation(self, schedule) -> list:
        # Lists use the view's prefetch (to_attr="current_rotation_rows");
        # a just-saved schedule has none, so it's one query then.
        rows = getattr(schedule, "current_rotation_rows", None)
        users = (
            [r.user for r in rows] if rows is not None else current_rotation(schedule)
        )
        return MemberUserSerializer(users, many=True).data

    def validate_rotation_user_ids(self, user_ids):
        if len(set(user_ids)) != len(user_ids):
            raise serializers.ValidationError("Each person can appear only once.")
        users = require_responders(self.context["organization"].pk, user_ids)
        return [users[user_id] for user_id in user_ids]  # keep the order

    def save(self, **kwargs):
        users = self.validated_data.pop("rotation_user_ids", None)
        with transaction.atomic():  # schedule and rotation: both or neither
            schedule = super().save(**kwargs)
            if users is not None:
                schedule.rotation.all().delete()
                RotationMember.objects.bulk_create(
                    RotationMember(schedule=schedule, user=user, position=n)
                    for n, user in enumerate(users)
                )
        # Drop a stale prefetch, so the response shows the new rotation.
        schedule.__dict__.pop("current_rotation_rows", None)
        return schedule


class ScheduleOverrideSerializer(serializers.ModelSerializer):
    user = MemberUserSerializer(read_only=True)
    user_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = ScheduleOverride
        fields = ["id", "user", "user_id", "start", "end", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_user_id(self, user_id):
        require_responders(self.context["organization"].pk, [user_id])
        return user_id

    def validate(self, attrs):
        if attrs["end"] <= attrs["start"]:
            raise serializers.ValidationError({"end": "Must be after start."})
        return attrs


class OnCallQuerySerializer(serializers.Serializer):
    at = serializers.DateTimeField(required=False, help_text="Default: now.")


class OnCallSerializer(serializers.Serializer):
    user = MemberUserSerializer(allow_null=True)
    source = serializers.ChoiceField(choices=["override", "rotation", "none"])
    start = serializers.DateTimeField(allow_null=True)
    end = serializers.DateTimeField(allow_null=True)
    at = serializers.DateTimeField()
