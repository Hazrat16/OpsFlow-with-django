import uuid

import django_filters
from django import forms
from django.core.exceptions import ValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field

from .models import Incident


class AssigneeField(forms.CharField):
    """Validated with the rest of the query string, so a bad value becomes
    {"assignee": [...]} in a 400 before any SQL runs."""

    def clean(self, value):
        value = super().clean(value)
        if value in ("", "me", "none"):
            return value
        try:
            return uuid.UUID(value)
        except ValueError:
            raise ValidationError(
                'Use "me", "none" or a user id.', code="invalid"
            ) from None


@extend_schema_field(OpenApiTypes.STR)
class AssigneeFilter(django_filters.CharFilter):
    """?assignee=me | none | <user id>."""

    field_class = AssigneeField

    def filter(self, qs, value):
        if value == "me":
            return qs.filter(assignee=self.parent.request.user)
        if value == "none":
            return qs.filter(assignee__isnull=True)
        if value:
            return qs.filter(assignee_id=value)
        return qs


class IncidentFilter(django_filters.FilterSet):
    # Repeatable: ?status=triggered&status=acknowledged means "open".
    # An unknown value is a 400 (MultipleChoiceFilter validates choices).
    status = django_filters.MultipleChoiceFilter(choices=Incident.Status.choices)
    severity = django_filters.MultipleChoiceFilter(choices=Incident.Severity.choices)
    service = django_filters.UUIDFilter(field_name="service_id")
    assignee = AssigneeFilter()

    class Meta:
        model = Incident
        fields = ["status", "severity", "service", "assignee"]
