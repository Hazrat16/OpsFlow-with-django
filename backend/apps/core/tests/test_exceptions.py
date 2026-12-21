"""The error envelope (Step 3.4): every API error has the same shape.

The HTTP tests go through the Services API because it's the only API so far;
what they check is the global handler, not anything service-specific.
"""

import pytest
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from django.urls import reverse
from rest_framework import exceptions

from apps.core.exceptions import Conflict, api_exception_handler
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from apps.services.tests.factories import ServiceFactory


def envelope(response):
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    return body["error"]


class TestHandlerUnit:
    """Calls the handler directly: no request, no database."""

    def handle(self, exc):
        response = api_exception_handler(exc, context={})
        return response.status_code, response.data["error"]

    def test_validation_error_with_field_errors(self):
        status, error = self.handle(exceptions.ValidationError({"slug": ["Taken."]}))
        assert status == 400
        assert error == {
            "code": "validation_error",
            "message": "Invalid input.",
            "details": {"slug": ["Taken."]},
        }

    def test_field_error_given_as_a_string_becomes_a_list(self):
        # What a service layer raises: ValidationError({"field": "msg"}).
        _, error = self.handle(
            exceptions.ValidationError({"email": "Already a member."})
        )
        assert error["details"] == {"email": ["Already a member."]}

    def test_nested_errors_are_left_alone(self):
        _, error = self.handle(
            exceptions.ValidationError({"user": {"email": ["Bad."]}})
        )
        assert error["details"] == {"user": {"email": ["Bad."]}}

    def test_validation_error_without_a_field(self):
        _, error = self.handle(exceptions.ValidationError("Not allowed."))
        assert error["details"] == {"non_field_errors": ["Not allowed."]}

    def test_custom_message_keeps_its_code(self):
        status, error = self.handle(Conflict("Has incidents."))
        assert (status, error["code"], error["message"]) == (
            409,
            "conflict",
            "Has incidents.",
        )
        assert error["details"] == {}

    def test_django_404_message_is_replaced(self):
        # get_object_or_404 says "No Organization matches the given query."
        _, error = self.handle(Http404("No Organization matches the given query."))
        assert error == {"code": "not_found", "message": "Not found.", "details": {}}

    def test_django_permission_denied(self):
        status, error = self.handle(DjangoPermissionDenied())
        assert (status, error["code"]) == (403, "permission_denied")

    def test_unexpected_exception_is_left_to_django(self):
        # None → the exception propagates: Django logs it and returns a bare
        # 500 with no internals (with DEBUG=False).
        assert api_exception_handler(ZeroDivisionError(), context={}) is None


@pytest.mark.django_db
class TestEnvelopeOverHTTP:
    @pytest.fixture
    def member(self):
        return MembershipFactory(role=Membership.Role.ADMIN)

    @pytest.fixture
    def url(self, member):
        return reverse("service-list", kwargs={"org_slug": member.organization.slug})

    @pytest.fixture
    def client(self, api_client, member):
        api_client.force_authenticate(member.user)
        return api_client

    def test_400_validation(self, client, url):
        error = envelope(client.post(url, {"slug": "has spaces"}))
        assert error["code"] == "validation_error"
        assert set(error["details"]) == {"name", "slug"}
        assert all(isinstance(m, list) for m in error["details"].values())

    def test_400_malformed_json(self, client, url):
        response = client.generic(
            "POST", url, "{not json", content_type="application/json"
        )
        assert response.status_code == 400
        assert envelope(response)["code"] == "parse_error"

    def test_401_anonymous(self, api_client, url):
        response = api_client.get(url)
        assert response.status_code == 401
        assert envelope(response)["code"] == "not_authenticated"

    def test_401_bad_token_hides_token_internals(self, api_client, url):
        # simplejwt's detail is a dict with a "messages" list describing the
        # token; the envelope keeps only code + message.
        api_client.credentials(HTTP_AUTHORIZATION="Bearer not.a.jwt")
        response = api_client.get(url)
        assert response.status_code == 401
        error = envelope(response)
        assert error["code"] == "token_not_valid"
        assert error["details"] == {}
        assert "messages" not in response.content.decode()

    def test_403_role_too_low(self, api_client, member, url):
        viewer = MembershipFactory(
            organization=member.organization, role=Membership.Role.VIEWER
        )
        api_client.force_authenticate(viewer.user)
        response = api_client.post(url, {"name": "X"})
        assert response.status_code == 403
        assert envelope(response)["code"] == "permission_denied"

    def test_404_does_not_name_the_model(self, client):
        response = client.get("/api/v1/orgs/nope/services/")
        assert response.status_code == 404
        assert envelope(response) == {
            "code": "not_found",
            "message": "Not found.",
            "details": {},
        }

    def test_405_keeps_the_allow_header(self, client, member):
        service = ServiceFactory(organization=member.organization)
        url = reverse(
            "service-detail",
            kwargs={"org_slug": member.organization.slug, "pk": service.pk},
        )
        response = client.put(url, {})
        assert response.status_code == 405
        assert envelope(response)["code"] == "method_not_allowed"
        assert "PATCH" in response["Allow"]

    def test_415_form_data(self, client, url):
        response = client.post(url, {"name": "x"}, format="multipart")
        assert response.status_code == 415
        assert envelope(response)["code"] == "unsupported_media_type"
