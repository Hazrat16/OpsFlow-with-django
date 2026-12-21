"""API errors: one exception class and the handler that shapes every error.

Every 4xx from the API has the same body (PLAN.md §4):

    {"error": {"code": "not_found", "message": "Not found.", "details": {}}}

- code:    stable, machine-readable; the frontend switches on it.
- message: human-readable; may change wording at any time.
- details: field errors for validation_error ({"slug": ["..."]}), else {}.
"""

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework import exceptions, status
from rest_framework.views import exception_handler as drf_exception_handler


class Conflict(exceptions.APIException):
    """409: the request is valid, but the current state of the data forbids it.

    Raise it from anywhere in a view; the exception handler turns it into
    a response, like NotFound (404) or PermissionDenied (403).
    """

    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state of the resource."
    default_code = "conflict"


class Gone(exceptions.APIException):
    """410: the thing existed but is no longer usable (an expired invitation)."""

    status_code = status.HTTP_410_GONE
    default_detail = "This resource is no longer available."
    default_code = "gone"


def api_exception_handler(exc, context):
    """REST_FRAMEWORK["EXCEPTION_HANDLER"]. Called for any exception a view raises."""
    # Django's own 404/403 carry messages like "No Organization matches the
    # given query." (model names, and different per model). Replace them
    # with DRF's generic ones before DRF converts them.
    if isinstance(exc, Http404):
        exc = exceptions.NotFound()
    elif isinstance(exc, DjangoPermissionDenied):
        exc = exceptions.PermissionDenied()

    # DRF builds the response (status, and headers like Allow/Retry-After)
    # and rolls back the request's transaction. Returns None for anything
    # that isn't an APIException: a bug. We leave those alone, so Django
    # logs the traceback and returns a 500 without any internal detail.
    response = drf_exception_handler(exc, context)
    if response is None:
        return None

    if isinstance(exc, exceptions.ValidationError):
        code = "validation_error"
        message = "Invalid input."
        details = exc.detail
        if not isinstance(details, dict):  # ValidationError("msg") or a list
            details = {"non_field_errors": details}
        # Serializers produce {"field": ["msg"]}; a service layer raising
        # ValidationError({"field": "msg"}) produces a bare string. Clients
        # get one shape: always a list per field.
        details = {
            field: errors if isinstance(errors, list | dict) else [errors]
            for field, errors in details.items()
        }
    elif isinstance(exc.detail, dict):
        # simplejwt's errors: {"detail": "...", "code": "...", "messages": [...]}.
        # "messages" describes the token's internals: not passed on.
        code = str(exc.detail.get("code", exc.default_code))
        message = str(exc.detail.get("detail", exc.default_detail))
        details = {}
    else:
        code = exc.get_codes()  # e.g. "not_found", "conflict"
        message = str(exc.detail)
        details = {}

    response.data = {"error": {"code": code, "message": message, "details": details}}
    return response
