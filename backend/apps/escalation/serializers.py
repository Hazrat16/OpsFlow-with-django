"""A policy and its rules are one document: the client sends the whole
ordered list of rules, and the policy's rules are replaced in one
transaction. Level = position in the list.

DRF doesn't write nested serializers by itself (it can't guess whether
"rules" means add, replace or merge), so create() and update() say it.
"""

from django.db import transaction
from rest_framework import serializers

from apps.organizations.serializers import MemberUserSerializer
from apps.organizations.services import require_responders
from apps.schedules.models import Schedule

from .models import MAX_DELAY_MINUTES, MAX_REPEATS, EscalationPolicy, EscalationRule

MAX_RULES = 10


class ScheduleSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()


class EscalationRuleSerializer(serializers.ModelSerializer):
    # Output: the targets, nested. Input: their ids (exactly one of them).
    target_user = MemberUserSerializer(read_only=True, allow_null=True)
    target_schedule = ScheduleSummarySerializer(read_only=True, allow_null=True)
    target_user_id = serializers.UUIDField(
        write_only=True, required=False, allow_null=True
    )
    target_schedule_id = serializers.UUIDField(
        write_only=True, required=False, allow_null=True
    )
    delay_minutes = serializers.IntegerField(min_value=1, max_value=MAX_DELAY_MINUTES)

    class Meta:
        model = EscalationRule
        fields = [
            "level",
            "delay_minutes",
            "target_user",
            "target_schedule",
            "target_user_id",
            "target_schedule_id",
        ]
        read_only_fields = ["level"]

    def validate(self, attrs):
        has_user = attrs.get("target_user_id") is not None
        has_schedule = attrs.get("target_schedule_id") is not None
        if has_user == has_schedule:
            raise serializers.ValidationError(
                "Give exactly one of target_user_id and target_schedule_id."
            )
        return attrs


class EscalationPolicySerializer(serializers.ModelSerializer):
    rules = EscalationRuleSerializer(many=True)
    repeat_count = serializers.IntegerField(
        min_value=0, max_value=MAX_REPEATS, default=0
    )

    class Meta:
        model = EscalationPolicy
        fields = ["id", "name", "repeat_count", "rules", "created_at"]
        read_only_fields = ["id", "created_at"]

    def validate_rules(self, rules):
        if not 1 <= len(rules) <= MAX_RULES:
            raise serializers.ValidationError(f"A policy has 1 to {MAX_RULES} rules.")
        org = self.context["organization"]
        # One query for all the users, one for all the schedules: not one per rule.
        user_ids = {r["target_user_id"] for r in rules if r.get("target_user_id")}
        users = require_responders(org.pk, user_ids) if user_ids else {}
        schedule_ids = {
            r["target_schedule_id"] for r in rules if r.get("target_schedule_id")
        }
        schedules = Schedule.objects.filter(
            organization=org, pk__in=schedule_ids
        ).in_bulk()
        if set(schedules) != schedule_ids:
            raise serializers.ValidationError("Unknown schedule.")
        return [
            EscalationRule(
                level=level,
                delay_minutes=rule["delay_minutes"],
                target_user=users.get(rule.get("target_user_id")),
                target_schedule=schedules.get(rule.get("target_schedule_id")),
            )
            for level, rule in enumerate(rules)
        ]

    def create(self, validated_data):
        rules = validated_data.pop("rules")
        with transaction.atomic():
            policy = EscalationPolicy.objects.create(**validated_data)
            self._replace_rules(policy, rules)
        return policy

    def update(self, policy, validated_data):
        rules = validated_data.pop("rules", None)
        with transaction.atomic():
            policy = super().update(policy, validated_data)
            if rules is not None:
                self._replace_rules(policy, rules)
        return policy

    def _replace_rules(self, policy, rules):
        policy.rules.all().delete()
        for rule in rules:
            rule.policy = policy
        EscalationRule.objects.bulk_create(rules)
        # Drop a stale prefetch so the response shows the new rules.
        policy._prefetched_objects_cache = {}
