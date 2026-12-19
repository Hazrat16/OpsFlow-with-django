import factory
from factory.django import DjangoModelFactory

from apps.incidents.models import Incident
from apps.services.tests.factories import ServiceFactory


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
    number = factory.Sequence(lambda n: n + 1)
    title = factory.Faker("sentence", nb_words=4)
