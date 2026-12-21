import factory
from django.db import transaction
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import UserFactory
from apps.incidents.models import Comment, Incident
from apps.incidents.services import next_incident_number
from apps.services.tests.factories import ServiceFactory


def _next_number(organization):
    with transaction.atomic():  # works in transaction=True tests too
        return next_incident_number(organization)


class IncidentFactory(DjangoModelFactory):
    """The incident's org is always its service's org, so this factory can't
    produce a cross-tenant incident.

    IncidentFactory()                            new org + service + incident
    IncidentFactory(service=svc)                 incident on an existing service
    IncidentFactory(service__organization=org)   new service inside `org`
    """

    class Meta:
        model = Incident

    service = factory.SubFactory(ServiceFactory)
    organization = factory.SelfAttribute("service.organization")
    # The real allocator, so the org's counter stays in step: an incident
    # created later through the API gets the next number, not a duplicate.
    number = factory.LazyAttribute(lambda o: _next_number(o.organization))
    title = factory.Faker("sentence", nb_words=4)


class CommentFactory(DjangoModelFactory):
    """Just the row. The API path (services.add_comment) also writes the
    "commented" event; tests about events use the service."""

    class Meta:
        model = Comment

    incident = factory.SubFactory(IncidentFactory)
    author = factory.SubFactory(UserFactory)
    body = factory.Faker("sentence")
