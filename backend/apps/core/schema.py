"""OpenAPI pieces shared by every endpoint (drf-spectacular)."""

from drf_spectacular.utils import OpenApiResponse
from rest_framework import serializers


class ErrorSerializer(serializers.Serializer):
    code = serializers.CharField(help_text="Stable machine-readable code.")
    message = serializers.CharField(help_text="Human-readable; wording may change.")
    details = serializers.DictField(
        help_text="Field errors for validation_error, otherwise empty."
    )


class ErrorResponseSerializer(serializers.Serializer):
    """Only used to document the error envelope; never instantiated."""

    error = ErrorSerializer()


def error(description: str) -> OpenApiResponse:
    return OpenApiResponse(ErrorResponseSerializer, description=description)


# The errors any tenant-scoped endpoint can return, for extend_schema(responses=...).
COMMON_ERRORS = {
    403: error("Not logged in."),
    404: error("No such organization (or you're not a member), or no such object."),
}
