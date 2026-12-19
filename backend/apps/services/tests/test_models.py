import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import RestrictedError

from apps.incidents.tests.factories import IncidentFactory
from apps.organizations.tests.factories import OrganizationFactory
from apps.services.models import Service

from .factories import ServiceFactory

pytestmark = pytest.mark.django_db


def test_str_is_name():
    assert str(ServiceFactory.build(name="Payments API")) == "Payments API"


def test_active_by_default():
    assert ServiceFactory().is_active


def test_slug_unique_within_org():
    service = ServiceFactory(slug="api")
    with pytest.raises(IntegrityError), transaction.atomic():
        ServiceFactory(organization=service.organization, slug="api")


def test_same_slug_allowed_in_different_orgs():
    ServiceFactory(slug="api")
    ServiceFactory(slug="api")
    assert Service.objects.filter(slug="api").count() == 2


def test_validation_reports_duplicate_slug():
    service = ServiceFactory(slug="api")
    with pytest.raises(ValidationError, match="already has a service"):
        ServiceFactory.build(organization=service.organization, slug="api").full_clean()


def test_db_rejects_uppercase_slug():
    with pytest.raises(IntegrityError), transaction.atomic():
        ServiceFactory(slug="API")


def test_cannot_delete_service_that_has_incidents():
    incident = IncidentFactory()
    with pytest.raises(RestrictedError):
        incident.service.delete()


def test_can_delete_service_without_incidents():
    service = ServiceFactory()
    service.delete()
    assert not Service.objects.exists()


def test_deleting_org_deletes_services_and_incidents():
    # The case PROTECT would block: the cascade reaches services before
    # incidents. RESTRICT allows it because the incidents are deleted too.
    org = OrganizationFactory()
    IncidentFactory.create_batch(2, service__organization=org)

    org.delete()

    assert not Service.objects.exists()
