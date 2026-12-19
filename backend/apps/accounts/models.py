import uuid

from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from django.db.models import Value
from django.db.models.functions import Lower


class UserManager(BaseUserManager):
    """`User.objects`. Replaces Django's UserManager, which requires a username."""

    # Lets migrations serialize this manager (needed for RunPython data migrations).
    use_in_migrations = True

    def _create_user(self, email, password, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address.")
        email = self.normalize_email(email)  # lowercases the domain part only
        # self.model is the class this manager is attached to (User), the same
        # idea as `cls` in a classmethod. It keeps the manager reusable.
        user = self.model(email=email, **extra_fields)
        user.set_password(password)  # hashes; None → unusable password
        user.save(using=self._db)
        return user

    def create_user(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", False)
        extra_fields.setdefault("is_superuser", False)
        return self._create_user(email, password, **extra_fields)

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        if extra_fields["is_staff"] is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields["is_superuser"] is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self._create_user(email, password, **extra_fields)

    def with_email(self, email):
        """Case-insensitive email match: WHERE LOWER(email) = LOWER(%s).

        Uses the same expression as the unique index in User.Meta, so Postgres
        can use that index. `email__iexact` would generate UPPER(email) instead,
        and that forces a scan of the whole table.
        """
        return self.alias(email_lower=Lower("email")).filter(
            email_lower=Lower(Value(email))
        )

    # Login (ModelBackend) looks users up through these, so
    # "Bob@Example.com" can log in as "bob@example.com".
    def get_by_natural_key(self, email):
        return self.with_email(email).get()

    async def aget_by_natural_key(self, email):
        return await self.with_email(email).aget()


class User(AbstractUser):
    """Log in with email. Inherits first_name, last_name, is_active, is_staff,
    is_superuser, groups, user_permissions, last_login, date_joined and
    password hashing from AbstractUser."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = None  # removes the inherited field (and its column)
    # unique=True is still required: Django's auth system check insists the
    # USERNAME_FIELD is unique, and only plain unique fields count for it.
    email = models.EmailField("email address", unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []  # extra prompts for `createsuperuser`; email + password are implicit

    objects = UserManager()

    class Meta:
        constraints = [
            # unique=True alone treats Bob@x.com and bob@x.com as different users.
            models.UniqueConstraint(
                Lower("email"),
                name="accounts_user_email_ci_unique",
                violation_error_message="A user with this email already exists.",
            ),
        ]

    def __str__(self) -> str:
        return self.email
