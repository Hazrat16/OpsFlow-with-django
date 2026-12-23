"""Phase 4.1: register, JWT login / refresh / logout, /me."""

from datetime import timedelta

import pytest
from django.urls import reverse
from rest_framework.throttling import ScopedRateThrottle
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from apps.accounts.models import User
from apps.accounts.serializers import RegisterSerializer
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory

from .factories import DEFAULT_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db

REGISTER = reverse("auth-register")
TOKEN = reverse("auth-token")
REFRESH = reverse("auth-token-refresh")
LOGOUT = reverse("auth-logout")
ME = reverse("me")


def error(response):
    return response.json()["error"]


def login(client, email, password=DEFAULT_PASSWORD, **extra):
    return client.post(TOKEN, {"email": email, "password": password}, **extra)


def bearer(client, access: str):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


class TestRegister:
    def payload(self, **overrides):
        return {
            "email": "ada@example.com",
            "password": "an-unguessable-passphrase",
            "first_name": "Ada",
            "last_name": "Lovelace",
            **overrides,
        }

    def test_creates_user_with_hashed_password(self, api_client):
        response = api_client.post(REGISTER, self.payload())
        assert response.status_code == 201
        assert set(response.json()) == {"id", "email", "first_name", "last_name"}
        user = User.objects.get(pk=response.json()["id"])
        assert user.password != "an-unguessable-passphrase"
        assert user.check_password("an-unguessable-passphrase")

    def test_password_is_never_returned(self, api_client):
        response = api_client.post(REGISTER, self.payload())
        assert "passphrase" not in response.content.decode()

    def test_email_domain_is_normalised(self, api_client):
        response = api_client.post(REGISTER, self.payload(email="Ada@EXAMPLE.com"))
        assert response.json()["email"] == "Ada@example.com"

    @pytest.mark.parametrize("email", ["ada@example.com", "ADA@Example.COM"])
    def test_existing_email_case_insensitive_is_400(self, api_client, email):
        UserFactory(email="ada@example.com")
        response = api_client.post(REGISTER, self.payload(email=email))
        assert response.status_code == 400
        assert set(error(response)["details"]) == {"email"}

    @pytest.mark.parametrize(
        "password",
        [
            "short",  # MinimumLengthValidator
            "password123",  # CommonPasswordValidator
            "8394712650",  # NumericPasswordValidator
            "ada@example.com",  # UserAttributeSimilarityValidator
        ],
    )
    def test_weak_passwords_are_400(self, api_client, password):
        response = api_client.post(REGISTER, self.payload(password=password))
        assert response.status_code == 400
        assert set(error(response)["details"]) == {"password"}

    def test_race_on_email_is_400_not_500(self, api_client, monkeypatch):
        UserFactory(email="ada@example.com")
        # Skip the pre-check: only the DB constraint is left to catch it.
        monkeypatch.setattr(RegisterSerializer, "validate_email", lambda self, v: v)
        response = api_client.post(REGISTER, self.payload(email="ADA@example.com"))
        assert response.status_code == 400
        assert set(error(response)["details"]) == {"email"}

    def test_cannot_register_as_staff(self, api_client):
        response = api_client.post(
            REGISTER, self.payload(is_staff=True, is_superuser=True)
        )
        user = User.objects.get(pk=response.json()["id"])
        assert not user.is_staff and not user.is_superuser

    def test_a_garbage_token_does_not_block_registration(self, api_client):
        bearer(api_client, "garbage")
        assert api_client.post(REGISTER, self.payload()).status_code == 201


class TestLogin:
    def test_returns_access_and_refresh(self, api_client):
        user = UserFactory()
        response = login(api_client, user.email)
        assert response.status_code == 200
        assert set(response.json()) == {"access", "refresh"}
        assert AccessToken(response.json()["access"])["user_id"] == str(user.pk)

    def test_email_is_case_insensitive(self, api_client):
        UserFactory(email="ada@example.com")
        assert login(api_client, "ADA@Example.com").status_code == 200

    @pytest.mark.parametrize("email", ["user@example.com", "nobody@example.com"])
    def test_wrong_password_and_unknown_email_look_the_same(self, api_client, email):
        UserFactory(email="user@example.com")
        response = login(api_client, email, password="wrong")
        assert response.status_code == 401
        # Same code and message either way: no account enumeration via login.
        assert error(response) == {
            "code": "no_active_account",
            "message": "No active account found with the given credentials",
            "details": {},
        }

    def test_inactive_user_cannot_log_in(self, api_client):
        user = UserFactory(is_active=False)
        assert login(api_client, user.email).status_code == 401

    def test_updates_last_login(self, api_client):
        user = UserFactory()
        login(api_client, user.email)
        user.refresh_from_db()
        assert user.last_login is not None


class TestAccessToken:
    def test_authenticates_requests(self, api_client):
        user = UserFactory()
        access = login(api_client, user.email).json()["access"]
        response = bearer(api_client, access).get(ME)
        assert response.status_code == 200
        assert response.json()["email"] == user.email

    def test_expired_token_is_401(self, api_client):
        token = AccessToken.for_user(UserFactory())
        token.set_exp(lifetime=-timedelta(seconds=1))
        response = bearer(api_client, str(token)).get(ME)
        assert response.status_code == 401
        assert error(response)["code"] == "token_not_valid"

    def test_tampered_token_is_401(self, api_client):
        access = str(AccessToken.for_user(UserFactory()))
        header, payload, signature = access.split(".")
        tampered = f"{header}.{payload}.{signature[::-1]}"
        assert bearer(api_client, tampered).get(ME).status_code == 401

    def test_refresh_token_is_not_an_access_token(self, api_client):
        refresh = str(RefreshToken.for_user(UserFactory()))
        assert bearer(api_client, refresh).get(ME).status_code == 401

    def test_deactivated_user_token_stops_working(self, api_client):
        user = UserFactory()
        access = str(AccessToken.for_user(user))
        user.is_active = False
        user.save()
        assert bearer(api_client, access).get(ME).status_code == 401


class TestRefreshAndLogout:
    @pytest.fixture
    def tokens(self, api_client):
        return login(api_client, UserFactory().email).json()

    def test_refresh_rotates_the_refresh_token(self, api_client, tokens):
        response = api_client.post(REFRESH, {"refresh": tokens["refresh"]})
        assert response.status_code == 200
        assert set(response.json()) == {"access", "refresh"}
        assert response.json()["refresh"] != tokens["refresh"]

    def test_a_used_refresh_token_cannot_be_reused(self, api_client, tokens):
        api_client.post(REFRESH, {"refresh": tokens["refresh"]})
        response = api_client.post(REFRESH, {"refresh": tokens["refresh"]})
        assert response.status_code == 401
        assert error(response)["code"] == "token_not_valid"

    def test_logout_blacklists_the_refresh_token(self, api_client, tokens):
        response = api_client.post(LOGOUT, {"refresh": tokens["refresh"]})
        assert response.status_code == 204
        assert (
            api_client.post(REFRESH, {"refresh": tokens["refresh"]}).status_code == 401
        )

    def test_logout_works_without_an_access_token(self, api_client, tokens):
        # The access token may already be expired when the user logs out.
        api_client.credentials()  # no Authorization header at all
        assert (
            api_client.post(LOGOUT, {"refresh": tokens["refresh"]}).status_code == 204
        )

    def test_logout_with_garbage_is_401(self, api_client):
        assert api_client.post(LOGOUT, {"refresh": "garbage"}).status_code == 401


class TestMe:
    @pytest.fixture
    def user(self):
        return UserFactory(first_name="Ada", last_name="Lovelace")

    @pytest.fixture
    def client(self, api_client, user):
        api_client.force_authenticate(user)
        return api_client

    def test_anonymous_is_401(self, api_client):
        assert api_client.get(ME).status_code == 401

    def test_lists_my_orgs_with_my_role(self, client, user):
        MembershipFactory(user=user, role=Membership.Role.OWNER, organization__name="B")
        MembershipFactory(
            user=user, role=Membership.Role.VIEWER, organization__name="A"
        )
        MembershipFactory()  # someone else's org
        body = client.get(ME).json()
        assert [(o["name"], o["role"]) for o in body["organizations"]] == [
            ("A", "viewer"),
            ("B", "owner"),
        ]

    def test_query_count(self, client, user, django_assert_num_queries):
        for _ in range(5):
            MembershipFactory(user=user)
        with django_assert_num_queries(1):  # memberships JOIN organizations
            client.get(ME)

    def test_patch_names(self, client, user):
        response = client.patch(ME, {"first_name": "Augusta"})
        assert response.status_code == 200
        user.refresh_from_db()
        assert (user.first_name, user.last_name) == ("Augusta", "Lovelace")

    def test_email_cannot_be_changed(self, client, user):
        client.patch(ME, {"email": "new@example.com"})
        user.refresh_from_db()
        assert user.email != "new@example.com"


def test_auth_endpoints_are_throttled(api_client, monkeypatch):
    # Rates are read when the throttle class is created: patch the class.
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"auth": "3/min"})
    for _ in range(3):
        assert login(api_client, "x@example.com", "wrong").status_code == 401
    response = login(api_client, "x@example.com", "wrong")
    assert response.status_code == 429
    assert error(response)["code"] == "throttled"
    assert "Retry-After" in response


def test_a_forged_forwarded_for_header_does_not_reset_the_limit(
    api_client, monkeypatch
):
    """Step 8.2: the limit follows the connection's address, not a header the
    client wrote (the real proxy chain is resolved by uvicorn, ADR 054)."""
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", {"auth": "2/min"})
    for n in range(2):
        login(api_client, "x@example.com", "wrong", HTTP_X_FORWARDED_FOR=f"10.0.0.{n}")
    response = login(
        api_client, "x@example.com", "wrong", HTTP_X_FORWARDED_FOR="10.0.0.99"
    )
    assert response.status_code == 429
