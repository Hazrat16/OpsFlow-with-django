from rest_framework import serializers

from apps.core.text import slug_from_name

from .models import INVITABLE_ROLES, Invitation, Membership, Organization

SLUG_MAX_LENGTH = Organization._meta.get_field("slug").max_length


class OrganizationSerializer(serializers.ModelSerializer):
    # The caller's role in this org (annotated by the queryset, or set by
    # the view). Lets the frontend show/hide admin UI without another call.
    role = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "role", "created_at"]
        read_only_fields = ["id", "created_at"]
        extra_kwargs = {
            "slug": {"required": False, "validators": []},  # checked in validate()
        }

    def get_role(self, organization) -> str | None:
        return getattr(organization, "my_role", None)

    def validate_slug(self, value: str) -> str:
        if self.instance is not None and value != self.instance.slug:
            # Slugs are in every URL and in the frontend's bookmarks.
            raise serializers.ValidationError("The slug can't be changed.")
        return value.lower()

    def validate(self, attrs: dict) -> dict:
        if self.instance is None:
            if "slug" not in attrs:
                attrs["slug"] = slug_from_name(attrs["name"], SLUG_MAX_LENGTH)
                if not attrs["slug"]:
                    raise serializers.ValidationError(
                        {
                            "slug": "Could not derive a slug from the name; please provide one."
                        }
                    )
            if Organization.objects.filter(slug=attrs["slug"]).exists():
                raise serializers.ValidationError(
                    {"slug": "This slug is already taken."}
                )
        return attrs


class MemberUserSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    email = serializers.EmailField()
    first_name = serializers.CharField()
    last_name = serializers.CharField()


class MembershipSerializer(serializers.ModelSerializer):
    user = MemberUserSerializer(read_only=True)
    joined_at = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "user", "role", "joined_at"]
        read_only_fields = ["id"]


class InvitationSerializer(serializers.ModelSerializer):
    """Never includes the token: it's only ever in the email."""

    role = serializers.ChoiceField(choices=INVITABLE_ROLES)
    invited_by_email = serializers.EmailField(
        source="invited_by.email", read_only=True, allow_null=True, default=None
    )

    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "invited_by_email", "expires_at", "created_at"]
        read_only_fields = ["id", "expires_at", "created_at"]


class AcceptInvitationSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=200, trim_whitespace=True)
