import pytest
from django.urls import reverse

from apps.accounts.models import User

from .factories import UserFactory

pytestmark = pytest.mark.django_db


# `admin_client` is a pytest-django fixture: a test client already logged in
# as a superuser.
@pytest.mark.parametrize(
    "url_name", ["admin:accounts_user_changelist", "admin:accounts_user_add"]
)
def test_admin_pages_load(admin_client, url_name):
    assert admin_client.get(reverse(url_name)).status_code == 200


def test_admin_change_page_loads(admin_client):
    user = UserFactory()
    url = reverse("admin:accounts_user_change", args=[user.pk])
    assert admin_client.get(url).status_code == 200


def test_admin_search_by_email(admin_client):
    UserFactory(email="needle@example.com")
    UserFactory(email="hay@example.com")
    response = admin_client.get(
        reverse("admin:accounts_user_changelist"), {"q": "needle"}
    )
    assert b"needle@example.com" in response.content
    assert b"hay@example.com" not in response.content


def test_admin_can_create_user(admin_client):
    response = admin_client.post(
        reverse("admin:accounts_user_add"),
        {
            "email": "new@example.com",
            "usable_password": "true",
            "password1": "a-Strong-passw0rd!",
            "password2": "a-Strong-passw0rd!",
        },
    )
    assert response.status_code == 302, response.context["adminform"].form.errors
    assert User.objects.get(email="new@example.com").check_password(
        "a-Strong-passw0rd!"
    )


def test_admin_rejects_case_insensitive_duplicate(admin_client):
    UserFactory(email="taken@example.com")
    response = admin_client.post(
        reverse("admin:accounts_user_add"),
        {
            "email": "TAKEN@example.com",
            "usable_password": "true",
            "password1": "a-Strong-passw0rd!",
            "password2": "a-Strong-passw0rd!",
        },
    )
    assert response.status_code == 200  # form re-rendered with an error
    assert b"already exists" in response.content
