import uuid

import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .factories import DEFAULT_PASSWORD, UserFactory

# Every test in this module may use the database. Each test runs inside a
# transaction that is rolled back afterwards, so tests never see each other's rows.
pytestmark = pytest.mark.django_db

User = get_user_model()


class TestCreateUser:
    def test_stores_email_and_hashes_password(self):
        user = User.objects.create_user(email="bob@example.com", password="s3cret-pass")

        assert user.email == "bob@example.com"
        assert user.password != "s3cret-pass"
        assert user.check_password("s3cret-pass")
        assert not user.is_staff
        assert not user.is_superuser
        assert user.is_active

    def test_primary_key_is_uuid(self):
        user = UserFactory()
        assert isinstance(user.pk, uuid.UUID)

    def test_lowercases_domain_but_keeps_local_part(self):
        user = User.objects.create_user(email="Bob@EXAMPLE.com", password="x")
        assert user.email == "Bob@example.com"

    @pytest.mark.parametrize("email", ["", None])
    def test_requires_email(self, email):
        with pytest.raises(ValueError, match="email"):
            User.objects.create_user(email=email, password="x")

    def test_without_password_is_unusable(self):
        # Invited users get an account before they choose a password.
        user = User.objects.create_user(email="invited@example.com")
        assert not user.has_usable_password()

    def test_str_is_email(self):
        assert str(UserFactory.build(email="a@b.com")) == "a@b.com"


class TestCreateSuperuser:
    def test_sets_staff_and_superuser(self):
        admin = User.objects.create_superuser(email="root@example.com", password="x")
        assert admin.is_staff and admin.is_superuser

    @pytest.mark.parametrize("flag", ["is_staff", "is_superuser"])
    def test_rejects_flag_set_to_false(self, flag):
        with pytest.raises(ValueError, match=flag):
            User.objects.create_superuser(
                email="root@example.com", password="x", **{flag: False}
            )


class TestEmailUniqueness:
    def test_duplicate_email_differing_only_in_case_is_rejected_by_db(self):
        UserFactory(email="bob@example.com")
        # atomic() wraps the failing INSERT in a savepoint. Without it, the
        # IntegrityError would break the test's transaction for any later query.
        with pytest.raises(IntegrityError), transaction.atomic():
            UserFactory(email="BOB@example.com")

    def test_model_validation_reports_case_insensitive_duplicate(self):
        # Forms and the admin call full_clean(), which checks constraints
        # before saving, so users get a message instead of a 500 error.
        UserFactory(email="bob@example.com")
        with pytest.raises(ValidationError, match="already exists"):
            UserFactory.build(email="Bob@Example.com").full_clean()


class TestLookupAndLogin:
    def test_get_by_natural_key_ignores_case(self):
        user = UserFactory(email="bob@example.com")
        assert User.objects.get_by_natural_key("BOB@Example.COM") == user

    def test_authenticate_with_differently_cased_email(self):
        user = UserFactory(email="bob@example.com")
        assert authenticate(email="Bob@Example.com", password=DEFAULT_PASSWORD) == user

    def test_authenticate_rejects_wrong_password(self):
        UserFactory(email="bob@example.com")
        assert authenticate(email="bob@example.com", password="wrong") is None

    def test_inactive_user_cannot_authenticate(self):
        UserFactory(email="bob@example.com", is_active=False)
        assert authenticate(email="bob@example.com", password=DEFAULT_PASSWORD) is None
