import pytest
from django.contrib.auth.hashers import check_password, identify_hasher, make_password
from django.test import override_settings

from apps.accounts.tests.factories import UserFactory
from config import settings as project_settings

pytestmark = pytest.mark.django_db


def test_production_hasher_is_argon2():
    # conftest swaps in MD5 for speed; this reads the real setting.
    with override_settings(PASSWORD_HASHERS=project_settings.PASSWORD_HASHERS):
        encoded = make_password("a-long-passphrase")
        assert identify_hasher(encoded).algorithm == "argon2"
        assert check_password("a-long-passphrase", encoded)


def test_old_pbkdf2_hashes_still_work_and_are_upgraded():
    with override_settings(PASSWORD_HASHERS=project_settings.PASSWORD_HASHERS):
        user = UserFactory()
        user.password = make_password("old-passphrase", hasher="pbkdf2_sha256")
        user.save()
        assert user.check_password("old-passphrase")  # upgrades on success
        user.refresh_from_db()
        assert user.password.startswith("argon2")
