from django.db import IntegrityError, transaction
from rest_framework import serializers

from apps.core.db import constraint_name
from apps.core.text import slug_from_name
from apps.escalation.models import EscalationPolicy
from apps.incidents.models import Incident

from .models import Service

SLUG_TAKEN = "This organization already has a service with this slug."
SLUG_MAX_LENGTH = Service._meta.get_field("slug").max_length


class OrgPolicyField(serializers.PrimaryKeyRelatedField):
    """An escalation policy id, looked up only in the URL's org."""

    def get_queryset(self):
        return EscalationPolicy.objects.filter(
            organization=self.context["organization"]
        )


class ServiceSerializer(serializers.ModelSerializer):
    """JSON <-> Service. Validates input on the way in, shapes output on the way out.

    `organization` is deliberately not a field: it comes from the URL, never
    from the request body, so a client can't create a service in another org.
    The view passes it in through the serializer's context.

    Validation runs in this order (DRF's `is_valid()`):
      1. each field's own checks       (required, max_length, slug format)
      2. validate_<field>(value)       one field, in isolation
      3. validate(attrs)               the whole object, several fields at once
    DRF never calls the model's full_clean(), so database rules a user can
    trip must be checked here too, or they surface as an IntegrityError (500).
    """

    # None: incidents on this service page nobody.
    escalation_policy = OrgPolicyField(required=False, allow_null=True)

    class Meta:
        model = Service
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "is_active",
            "escalation_policy",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]
        # Optional on create (derived from the name, see validate()).
        extra_kwargs = {"slug": {"required": False}}

    # -- field level ---------------------------------------------------------

    def validate_slug(self, value: str) -> str:
        # Normalise here; the DB check constraint requires lowercase.
        return value.lower()

    # -- object level --------------------------------------------------------

    def validate(self, attrs: dict) -> dict:
        creating = self.instance is None

        if creating and "slug" not in attrs:
            # Needs another field (name), so it can't be a validate_slug rule.
            attrs["slug"] = self._slug_from_name(attrs["name"])

        if "slug" in attrs and self._slug_taken(attrs["slug"]):
            raise serializers.ValidationError({"slug": SLUG_TAKEN})

        if (
            not creating
            and attrs.get("is_active") is False
            and self.instance.is_active
            and self._has_open_incidents()
        ):
            raise serializers.ValidationError(
                {"is_active": "Resolve this service's open incidents first."}
            )
        return attrs

    def _slug_from_name(self, name: str) -> str:
        slug = slug_from_name(name, SLUG_MAX_LENGTH)
        if not slug:  # e.g. name "!!!" has no slug-able characters
            raise serializers.ValidationError(
                {"slug": "Could not derive a slug from the name; please provide one."}
            )
        return slug

    def _slug_taken(self, slug: str) -> bool:
        duplicates = Service.objects.filter(
            organization=self.context["organization"], slug=slug
        )
        if self.instance is not None:  # updating: don't collide with yourself
            duplicates = duplicates.exclude(pk=self.instance.pk)
        return duplicates.exists()

    def _has_open_incidents(self) -> bool:
        return Incident.objects.filter(
            service=self.instance,
            status__in=[Incident.Status.TRIGGERED, Incident.Status.ACKNOWLEDGED],
        ).exists()

    # -- saving: the race backstop ---------------------------------------------

    def save(self, **kwargs):
        # validate() checked the slug, but two requests can both pass that
        # check before either inserts. The unique constraint stops the second;
        # turn that into the same 400 instead of a 500. The savepoint
        # (atomic) keeps the surrounding transaction usable after the error.
        try:
            with transaction.atomic():
                return super().save(**kwargs)
        except IntegrityError as exc:
            if constraint_name(exc) == "services_service_unique_org_slug":
                raise serializers.ValidationError({"slug": SLUG_TAKEN}) from exc
            raise
