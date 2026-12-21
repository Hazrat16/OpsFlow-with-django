"""Fixtures for the incident tests: one org with a service and a responder."""

import pytest

from apps.incidents import services
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.services.tests.factories import ServiceFactory

Role = Membership.Role


@pytest.fixture
def org():
    return OrganizationFactory()


@pytest.fixture
def service(org):
    return ServiceFactory(organization=org, name="Payments API")


@pytest.fixture
def responder(org):
    return MembershipFactory(organization=org, role=Role.RESPONDER).user


@pytest.fixture
def incident(service, responder):
    """#1, triggered, created through the service layer (so it has its
    "triggered" event, like every real incident)."""
    return services.create_incident(
        organization=service.organization,
        service=service,
        title="DB down",
        actor=responder,
    )


@pytest.fixture
def as_responder(api_client, responder):
    api_client.force_authenticate(responder)
    return api_client
