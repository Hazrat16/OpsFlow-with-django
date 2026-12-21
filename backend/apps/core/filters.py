import django_filters
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import filters


class OrderingFilter(filters.OrderingFilter):
    """?ordering=name / ?ordering=-created_at, always ending in a unique field.

    Rows that tie on the requested field (two services both named "API")
    otherwise come back in whatever order Postgres picks, which can differ
    between two queries: cursor pagination would then repeat or skip rows
    across pages. Appending "id" makes the order total.

    Views must list `ordering_fields` explicitly; DRF's default is every
    serializer field, which would let clients sort by unindexed columns.
    """

    def get_default_valid_fields(self, queryset, view, context=None):
        # DRF's fallback when a view sets no ordering_fields: every serializer
        # field. Ours: none, so ?ordering= is ignored unless a view opts in.
        return []

    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view)
        if ordering and not any(f.lstrip("-") in ("id", "pk") for f in ordering):
            ordering = [*ordering, "id"]
        return ordering


# Schema: a plain boolean (otherwise: type boolean with a string enum).
@extend_schema_field(OpenApiTypes.BOOL)
class StrictBooleanFilter(django_filters.TypedChoiceFilter):
    """?flag=true / ?flag=false, and a 400 for anything else.

    django-filter's BooleanFilter maps an unrecognised value ("maybe",
    "ture") to "no filter", silently returning every row: a client with a
    typo gets wrong data instead of an error.
    """

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("choices", [("true", "true"), ("false", "false")])
        kwargs.setdefault("coerce", lambda value: value == "true")
        super().__init__(*args, **kwargs)
