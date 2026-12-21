import uuid

import pytest
from django.urls import reverse

from apps.incidents.tests.factories import IncidentFactory
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.services.models import Service

from .factories import ServiceFactory

pytestmark = pytest.mark.django_db


def list_url(org):
    return reverse("service-list", kwargs={"org_slug": org.slug})


def detail_url(service, org=None):
    org = org or service.organization
    return reverse("service-detail", kwargs={"org_slug": org.slug, "pk": service.pk})


@pytest.fixture
def member():
    """A logged-in-able user who belongs to one org."""
    return MembershipFactory()


@pytest.fixture
def client(api_client, member):
    api_client.force_authenticate(member.user)  # skip login; auth is tested in Phase 4
    return api_client


@pytest.fixture
def org(member):
    return member.organization


class TestAuthAndTenancy:
    def test_anonymous_is_rejected(self, api_client, org):
        # 403, not 401: SessionAuthentication sends no WWW-Authenticate header,
        # and HTTP says a 401 must have one. With JWT (Phase 4) this becomes 401.
        assert api_client.get(list_url(org)).status_code == 403

    def test_non_member_gets_404_not_403(self, client):
        other_org = ServiceFactory().organization
        assert client.get(list_url(other_org)).status_code == 404

    def test_unknown_org_is_404(self, client):
        assert client.get("/api/v1/orgs/does-not-exist/services/").status_code == 404

    def test_list_contains_only_this_orgs_services(self, client, org):
        ServiceFactory(organization=org, name="Mine")
        ServiceFactory(name="Someone else's")
        response = client.get(list_url(org))
        assert [s["name"] for s in response.json()] == ["Mine"]

    def test_other_orgs_service_through_my_org_url_is_404(self, client, org):
        foreign = ServiceFactory()  # known UUID, different tenant
        assert client.get(detail_url(foreign, org=org)).status_code == 404


class TestList:
    def test_shape_and_order(self, client, org):
        ServiceFactory(organization=org, name="Web", slug="web")
        ServiceFactory(organization=org, name="API", slug="api")
        body = client.get(list_url(org)).json()
        assert [s["name"] for s in body] == ["API", "Web"]
        assert set(body[0]) == {
            "id",
            "name",
            "slug",
            "description",
            "is_active",
            "created_at",
            "updated_at",
        }

    def test_query_count_does_not_grow_with_rows(
        self, client, org, django_assert_max_num_queries
    ):
        ServiceFactory.create_batch(10, organization=org)
        # session-less auth (force_authenticate) → org lookup + service list
        with django_assert_max_num_queries(2):
            assert client.get(list_url(org)).status_code == 200


class TestCreate:
    def test_creates_in_the_url_org(self, client, org):
        response = client.post(list_url(org), {"name": "Payments", "slug": "payments"})
        assert response.status_code == 201
        service = Service.objects.get(pk=response.json()["id"])
        assert service.organization == org
        assert response.json()["is_active"] is True

    def test_organization_in_body_is_ignored(self, client, org):
        other_org = OrganizationFactory()
        response = client.post(
            list_url(org),
            {"name": "Sneaky", "slug": "sneaky", "organization": str(other_org.pk)},
        )
        assert response.status_code == 201
        assert Service.objects.get(slug="sneaky").organization == org

    def test_read_only_fields_are_ignored(self, client, org):
        fake_id = str(uuid.uuid4())
        response = client.post(list_url(org), {"id": fake_id, "name": "X", "slug": "x"})
        assert response.status_code == 201
        assert response.json()["id"] != fake_id

    def test_slug_is_lowercased(self, client, org):
        response = client.post(list_url(org), {"name": "API", "slug": "Public-API"})
        assert response.status_code == 201
        assert response.json()["slug"] == "public-api"

    @pytest.mark.parametrize("slug", ["api", "API"])
    def test_duplicate_slug_is_400_not_500(self, client, org, slug):
        ServiceFactory(organization=org, slug="api")
        response = client.post(list_url(org), {"name": "API 2", "slug": slug})
        assert response.status_code == 400
        assert "slug" in response.json()

    def test_same_slug_as_another_org_is_fine(self, client, org):
        ServiceFactory(slug="api")
        assert (
            client.post(list_url(org), {"name": "API", "slug": "api"}).status_code
            == 201
        )

    @pytest.mark.parametrize(
        ("payload", "bad_field"),
        [
            ({"slug": "x"}, "name"),
            ({"name": "X"}, "slug"),
            ({"name": "X", "slug": "has spaces"}, "slug"),
            ({"name": "x" * 101, "slug": "x"}, "name"),
        ],
    )
    def test_invalid_input_is_400(self, client, org, payload, bad_field):
        response = client.post(list_url(org), payload)
        assert response.status_code == 400
        assert bad_field in response.json()


class TestRetrieveUpdateDelete:
    def test_retrieve(self, client, org):
        service = ServiceFactory(organization=org, name="API")
        response = client.get(detail_url(service))
        assert response.status_code == 200
        assert response.json()["id"] == str(service.pk)

    def test_patch_updates_only_sent_fields(self, client, org):
        service = ServiceFactory(organization=org, name="API", slug="api")
        response = client.patch(
            detail_url(service), {"is_active": False}, format="json"
        )
        assert response.status_code == 200
        service.refresh_from_db()
        assert service.is_active is False
        assert service.slug == "api"

    def test_patch_keeping_own_slug_is_not_a_duplicate(self, client, org):
        service = ServiceFactory(organization=org, slug="api")
        response = client.patch(detail_url(service), {"slug": "api"})
        assert response.status_code == 200

    def test_patch_to_taken_slug_is_400(self, client, org):
        ServiceFactory(organization=org, slug="api")
        service = ServiceFactory(organization=org, slug="web")
        response = client.patch(detail_url(service), {"slug": "api"})
        assert response.status_code == 400

    def test_delete(self, client, org):
        service = ServiceFactory(organization=org)
        assert client.delete(detail_url(service)).status_code == 204
        assert not Service.objects.filter(pk=service.pk).exists()

    def test_delete_with_incidents_is_409(self, client, org):
        incident = IncidentFactory(service__organization=org)
        response = client.delete(detail_url(incident.service))
        assert response.status_code == 409
        assert "Deactivate" in response.json()["detail"]
        assert Service.objects.filter(pk=incident.service.pk).exists()

    def test_form_data_is_rejected(self, client, org):
        # JSON-only API (see DEFAULT_PARSER_CLASSES).
        response = client.post(
            list_url(org), {"name": "X", "slug": "x"}, format="multipart"
        )
        assert response.status_code == 415

    def test_unknown_id_is_404(self, client, org):
        url = reverse(
            "service-detail", kwargs={"org_slug": org.slug, "pk": uuid.uuid4()}
        )
        assert client.get(url).status_code == 404

    def test_put_is_not_allowed(self, client, org):
        # PATCH only (http_method_names on the viewset).
        service = ServiceFactory(organization=org)
        response = client.put(detail_url(service), {"name": "X", "slug": "x"})
        assert response.status_code == 405

    def test_non_uuid_id_is_404(self, client, org):
        # The router's <uuid:pk> converter rejects it before the view runs.
        url = list_url(org) + "not-a-uuid/"
        assert client.get(url).status_code == 404
