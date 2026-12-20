from rest_framework import serializers

from .models import Service


class ServiceSerializer(serializers.ModelSerializer):
    """JSON <-> Service. Validates input on the way in, shapes output on the way out.

    `organization` is deliberately not a field: it comes from the URL, never
    from the request body, so a client can't create a service in another org.
    The view passes it in through the serializer's context.
    """

    class Meta:
        model = Service
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_slug(self, value: str) -> str:
        # validate_<field> runs after the field's own checks (SlugField format).
        # DRF does NOT run the model's constraints (it never calls full_clean),
        # so without these checks a duplicate or uppercase slug would reach
        # Postgres and come back as an IntegrityError: a 500 instead of a 400.
        value = value.lower()
        organization = self.context["organization"]
        duplicates = Service.objects.filter(organization=organization, slug=value)
        if self.instance is not None:  # updating: don't collide with yourself
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(
                "This organization already has a service with this slug."
            )
        return value
