from datetime import timedelta

import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Invitation, Membership, Organization
from apps.organizations.services import hash_token


class OrganizationFactory(DjangoModelFactory):
    class Meta:
        model = Organization

    name = factory.Sequence(lambda n: f"Org {n}")
    # LazyAttribute computes a field from the object's other fields.
    slug = factory.LazyAttribute(lambda o: o.name.lower().replace(" ", "-"))


class MembershipFactory(DjangoModelFactory):
    """MembershipFactory() also creates the org and the user it needs.
    MembershipFactory(organization=org, role=Membership.Role.OWNER) reuses yours."""

    class Meta:
        model = Membership

    organization = factory.SubFactory(OrganizationFactory)
    user = factory.SubFactory(UserFactory)
    role = Membership.Role.RESPONDER


class InvitationFactory(DjangoModelFactory):
    """InvitationFactory(token="abc") stores hash_token("abc"), so a test can
    accept the invitation with the plain token (normally only in the email)."""

    class Meta:
        model = Invitation

    class Params:
        token = factory.Sequence(lambda n: f"test-token-{n}")

    organization = factory.SubFactory(OrganizationFactory)
    email = factory.Sequence(lambda n: f"invitee{n}@example.com")
    role = Membership.Role.RESPONDER
    token_hash = factory.LazyAttribute(lambda o: hash_token(o.token))
    expires_at = factory.LazyFunction(lambda: timezone.now() + timedelta(days=7))
