import factory
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Membership, Organization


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
