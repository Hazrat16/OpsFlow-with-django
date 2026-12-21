from rest_framework import status
from rest_framework.exceptions import APIException


class Conflict(APIException):
    """409: the request is valid, but the current state of the data forbids it.

    Raise it from anywhere in a view; DRF's exception handler turns it into
    a response, like NotFound (404) or PermissionDenied (403).
    """

    status_code = status.HTTP_409_CONFLICT
    default_detail = "The request conflicts with the current state of the resource."
    default_code = "conflict"
