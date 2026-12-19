import factory
from factory.django import DjangoModelFactory, Password

from apps.accounts.models import User

DEFAULT_PASSWORD = "correct-horse-battery-staple"


class UserFactory(DjangoModelFactory):
    """UserFactory() saves a user; UserFactory.build() makes an unsaved one.
    Override any field: UserFactory(email="x@y.com", is_staff=True)."""

    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"user{n}@example.com")
    first_name = factory.Faker("first_name")
    last_name = factory.Faker("last_name")
    password = Password(DEFAULT_PASSWORD)  # stored hashed, like set_password()
