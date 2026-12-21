import pytest
from django.core.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.core.filters import OrderingFilter, StrictBooleanFilter


class FakeView:
    ordering = ["name"]
    ordering_fields = ["name", "created_at"]


def ordering_for(query: str, view=None):
    request = Request(APIRequestFactory().get(f"/x/{query}"))
    return OrderingFilter().get_ordering(
        request, queryset=None, view=view or FakeView()
    )


class TestOrderingFilter:
    # Unit tests on purpose: whether ties come back in a stable order without
    # "id" depends on Postgres's physical row order, so an HTTP test on a small
    # table passes either way (checked: it did).

    def test_default_ordering_gets_id_tiebreaker(self):
        assert list(ordering_for("")) == ["name", "id"]

    def test_requested_ordering_gets_id_tiebreaker(self):
        assert list(ordering_for("?ordering=-created_at")) == ["-created_at", "id"]

    @pytest.mark.parametrize(
        ("query", "expected"),
        [("?ordering=-id", ["-id"]), ("?ordering=name,id", ["name", "id"])],
    )
    def test_no_second_id_when_already_unique(self, query, expected):
        class SortableByIdView(FakeView):
            ordering_fields = ["name", "id"]

        assert list(ordering_for(query, SortableByIdView())) == expected


class TestStrictBooleanFilter:
    @pytest.mark.parametrize(("raw", "value"), [("true", True), ("false", False)])
    def test_valid_values(self, raw, value):
        assert StrictBooleanFilter().field.clean(raw) is value

    @pytest.mark.parametrize("raw", ["maybe", "True", "1", "yes"])
    def test_anything_else_is_invalid(self, raw):
        with pytest.raises(ValidationError):
            StrictBooleanFilter().field.clean(raw)
