from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.core.db import constraint_name
from apps.organizations.models import Membership

from .models import User

EMAIL_TAKEN = "A user with this email already exists."
EMAIL_CONSTRAINTS = {"accounts_user_email_ci_unique", "accounts_user_email_key"}


class RegisterSerializer(serializers.ModelSerializer):
    # write_only: accepted in the request, never included in a response.
    password = serializers.CharField(
        write_only=True, trim_whitespace=False, style={"input_type": "password"}
    )

    class Meta:
        model = User
        fields = ["id", "email", "password", "first_name", "last_name"]
        read_only_fields = ["id"]
        # The model field's unique=True would add DRF's UniqueValidator,
        # which is case-sensitive. validate_email does it case-insensitively.
        extra_kwargs = {"email": {"validators": []}}

    def validate_email(self, value: str) -> str:
        value = User.objects.normalize_email(value)  # lowercases the domain
        if User.objects.with_email(value).exists():
            raise serializers.ValidationError(EMAIL_TAKEN)
        return value

    def validate(self, attrs: dict) -> dict:
        # Django's AUTH_PASSWORD_VALIDATORS: length, common passwords,
        # all-numeric, and "too similar to your email/name" (needs the user,
        # so this is object-level: an unsaved User built from the other fields).
        user = User(**{k: v for k, v in attrs.items() if k != "password"})
        try:
            password_validation.validate_password(attrs["password"], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError({"password": list(exc.messages)}) from exc
        return attrs

    def create(self, validated_data: dict) -> User:
        try:
            with transaction.atomic():
                # create_user hashes the password; never User(password=...).
                return User.objects.create_user(**validated_data)
        except IntegrityError as exc:  # two sign-ups with one email at once
            if constraint_name(exc) in EMAIL_CONSTRAINTS:
                raise serializers.ValidationError({"email": EMAIL_TAKEN}) from exc
            raise


class MembershipSummarySerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="organization.id", read_only=True)
    name = serializers.CharField(source="organization.name", read_only=True)
    slug = serializers.CharField(source="organization.slug", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "name", "slug", "role"]


class MeSerializer(serializers.ModelSerializer):
    """The logged-in user, and the orgs they belong to (the frontend's org
    switcher needs both on page load)."""

    organizations = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "organizations"]
        # Changing email needs a verification flow; not in v1.
        read_only_fields = ["id", "email"]

    # drf-spectacular can't infer a method field's type: declare it.
    @extend_schema_field(MembershipSummarySerializer(many=True))
    def get_organizations(self, user) -> list[dict]:
        memberships = (
            Membership.objects.filter(user=user)
            .select_related("organization")
            .order_by("organization__name")
        )
        return MembershipSummarySerializer(memberships, many=True).data
