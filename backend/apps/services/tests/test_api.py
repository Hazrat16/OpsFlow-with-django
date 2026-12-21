import uuid

import factory
import pytest
from django.urls import reverse
from django.utils import timezone

from apps.incidents.models import Incident
from apps.incidents.tests.factories import IncidentFactory
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.services.models import Service
from apps.services.serializers import ServiceSerializer

from .factories import ServiceFactory

pytestmark = pytest.mark.django_db


def list_url(org):
    return reverse("service-list", kwargs={"org_slug": org.slug})


def detail_url(service, org=None):
    org = org or service.organization
    return reverse("service-detail", kwargs={"org_slug": org.slug, "pk": service.pk})


def error_fields(response):
    """The fields named in a validation_error envelope."""
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    return set(error["details"])


def resolved():
    """IncidentFactory kwargs for a resolved incident (the DB requires
    resolved_at >= triggered_at, so both come from one clock reading)."""
    now = timezone.now()
    return {"status": Incident.Status.RESOLVED, "triggered_at": now, "resolved_at": now}


@pytest.fixture
def member():
    """An admin of one org: admins manage services. What each role may do
    is tested in organizations/tests/test_rbac.py."""
    return MembershipFactory(role=Membership.Role.ADMIN)


@pytest.fixture
def client(api_client, member):
    api_client.force_authenticate(member.user)  # skip login; auth is tested in Phase 4
    return api_client


@pytest.fixture
def org(member):
    return member.organization


class TestAuthAndTenancy:
    def test_anonymous_is_401(self, api_client, org):
        # 401 (not 403) since JWT: JWTAuthentication sends the
        # "WWW-Authenticate: Bearer" header that a 401 requires.
        response = api_client.get(list_url(org))
        assert response.status_code == 401
        assert response["WWW-Authenticate"].startswith("Bearer")

    def test_non_member_gets_404_not_403(self, client):
        other_org = ServiceFactory().organization
        assert client.get(list_url(other_org)).status_code == 404

    def test_unknown_org_is_404(self, client):
        assert client.get("/api/v1/orgs/does-not-exist/services/").status_code == 404

    def test_list_contains_only_this_orgs_services(self, client, org):
        ServiceFactory(organization=org, name="Mine")
        ServiceFactory(name="Someone else's")
        response = client.get(list_url(org))
        assert [s["name"] for s in response.json()["results"]] == ["Mine"]

    def test_other_orgs_service_through_my_org_url_is_404(self, client, org):
        foreign = ServiceFactory()  # known UUID, different tenant
        assert client.get(detail_url(foreign, org=org)).status_code == 404


class TestList:
    def test_shape_and_order(self, client, org):
        ServiceFactory(organization=org, name="Web", slug="web")
        ServiceFactory(organization=org, name="API", slug="api")
        body = client.get(list_url(org)).json()
        assert set(body) == {"next", "previous", "results"}
        assert [s["name"] for s in body["results"]] == ["API", "Web"]
        assert set(body["results"][0]) == {
            "id",
            "name",
            "slug",
            "description",
            "is_active",
            "escalation_policy",
            "created_at",
            "updated_at",
        }

    def test_query_count_does_not_grow_with_rows(
        self, client, org, django_assert_max_num_queries
    ):
        ServiceFactory.create_batch(10, organization=org)
        # session-less auth (force_authenticate) → org lookup + one page.
        # Cursor pagination never runs a COUNT query.
        with django_assert_max_num_queries(2):
            assert client.get(list_url(org)).status_code == 200


class TestPagination:
    def test_pages_through_ties_without_repeats_or_gaps(self, client, org):
        # Same name on every row: only the appended "id" orders them.
        created = {
            str(s.pk)
            for s in ServiceFactory.create_batch(
                5,
                organization=org,
                name="Same",
                slug=factory.Sequence(lambda n: f"s{n}"),
            )
        }
        seen, url = [], f"{list_url(org)}?page_size=2"
        while url:
            body = client.get(url).json()
            assert len(body["results"]) <= 2
            seen += [s["id"] for s in body["results"]]
            url = body["next"]
        assert len(seen) == 5
        assert set(seen) == created

    def test_previous_link(self, client, org):
        ServiceFactory.create_batch(3, organization=org)
        first = client.get(f"{list_url(org)}?page_size=2").json()
        assert first["previous"] is None
        second = client.get(first["next"]).json()
        back = client.get(second["previous"]).json()
        assert back["results"] == first["results"]

    def test_page_size_is_capped(self, client, org):
        ServiceFactory.create_batch(3, organization=org)
        body = client.get(f"{list_url(org)}?page_size=1000").json()
        assert len(body["results"]) == 3  # 1000 → max_page_size (100), not an error

    def test_garbage_cursor_is_404(self, client, org):
        response = client.get(f"{list_url(org)}?cursor=garbage")
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "not_found"


class TestFiltering:
    def test_filter_by_is_active(self, client, org):
        ServiceFactory(organization=org, name="On")
        ServiceFactory(organization=org, name="Off", is_active=False)
        body = client.get(f"{list_url(org)}?is_active=false").json()
        assert [s["name"] for s in body["results"]] == ["Off"]

    def test_invalid_filter_value_is_400(self, client, org):
        response = client.get(f"{list_url(org)}?is_active=maybe")
        assert error_fields(response) == {"is_active"}

    def test_search_matches_name_or_slug_case_insensitively(self, client, org):
        ServiceFactory(organization=org, name="Payments API", slug="pay")
        ServiceFactory(organization=org, name="Web", slug="checkout-web")
        ServiceFactory(organization=org, name="Postgres", slug="db")
        body = client.get(f"{list_url(org)}?search=PAY").json()
        assert [s["name"] for s in body["results"]] == ["Payments API"]
        body = client.get(f"{list_url(org)}?search=checkout").json()
        assert [s["name"] for s in body["results"]] == ["Web"]

    def test_search_stays_inside_the_org(self, client, org):
        ServiceFactory(name="Payments")  # another org
        body = client.get(f"{list_url(org)}?search=pay").json()
        assert body["results"] == []

    def test_ordering(self, client, org):
        for name in ["B", "A", "C"]:  # created in this order
            ServiceFactory(organization=org, name=name)
        body = client.get(f"{list_url(org)}?ordering=-created_at").json()
        assert [s["name"] for s in body["results"]] == ["C", "A", "B"]

    def test_ordering_by_a_field_not_allowed_falls_back_to_default(self, client, org):
        ServiceFactory(organization=org, name="B", description="a")
        ServiceFactory(organization=org, name="A", description="b")
        body = client.get(f"{list_url(org)}?ordering=description").json()
        assert [s["name"] for s in body["results"]] == ["A", "B"]

    def test_filters_add_no_queries(self, client, org, django_assert_max_num_queries):
        ServiceFactory.create_batch(5, organization=org)
        with django_assert_max_num_queries(2):
            client.get(f"{list_url(org)}?is_active=true&search=a&ordering=name")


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

    def test_form_data_is_rejected(self, client, org):
        # JSON-only API (see DEFAULT_PARSER_CLASSES).
        response = client.post(
            list_url(org), {"name": "X", "slug": "x"}, format="multipart"
        )
        assert response.status_code == 415


class TestValidation:
    """Step 3.3: one test (at least) per rule in ServiceSerializer."""

    @pytest.mark.parametrize(
        ("payload", "bad_field"),
        [
            ({"slug": "x"}, "name"),  # required
            ({"name": "   ", "slug": "x"}, "name"),  # trimmed → blank
            ({"name": "x" * 101, "slug": "x"}, "name"),  # max_length
            ({"name": "X", "slug": "has spaces"}, "slug"),  # slug format
            ({"name": "X", "slug": "x" * 51}, "slug"),  # max_length
            ({"name": "X", "is_active": "maybe"}, "is_active"),  # not a boolean
        ],
    )
    def test_field_rules(self, client, org, payload, bad_field):
        assert error_fields(client.post(list_url(org), payload)) == {bad_field}

    def test_all_field_errors_are_reported_at_once(self, client, org):
        response = client.post(list_url(org), {"name": "", "slug": "has spaces"})
        assert error_fields(response) == {"name", "slug"}

    def test_slug_is_lowercased(self, client, org):
        response = client.post(list_url(org), {"name": "API", "slug": "Public-API"})
        assert response.status_code == 201
        assert response.json()["slug"] == "public-api"

    # -- slug derived from the name (object-level: needs two fields) --------

    def test_slug_is_derived_from_name_when_omitted(self, client, org):
        response = client.post(list_url(org), {"name": "Payments API (EU)"})
        assert response.status_code == 201
        assert response.json()["slug"] == "payments-api-eu"

    def test_derived_slug_fits_the_column(self, client, org):
        name = "a" * 49 + " b"  # slugify → "aaa…a-b" (51 chars); cut at 50
        response = client.post(list_url(org), {"name": name})
        assert response.status_code == 201
        assert response.json()["slug"] == "a" * 49  # trailing "-" stripped

    def test_name_without_sluggable_characters_needs_a_slug(self, client, org):
        assert error_fields(client.post(list_url(org), {"name": "!!!"})) == {"slug"}

    def test_renaming_does_not_change_the_slug(self, client, org):
        service = ServiceFactory(organization=org, name="Web", slug="web")
        response = client.patch(detail_url(service), {"name": "Website"})
        assert response.json()["slug"] == "web"

    # -- unique slug per org --------------------------------------------------

    @pytest.mark.parametrize("slug", ["api", "API"])
    def test_duplicate_slug_is_400_not_500(self, client, org, slug):
        ServiceFactory(organization=org, slug="api")
        response = client.post(list_url(org), {"name": "API 2", "slug": slug})
        assert error_fields(response) == {"slug"}

    def test_duplicate_derived_slug_is_400(self, client, org):
        ServiceFactory(organization=org, slug="payments")
        response = client.post(list_url(org), {"name": "Payments"})
        assert error_fields(response) == {"slug"}

    def test_same_slug_as_another_org_is_fine(self, client, org):
        ServiceFactory(slug="api")
        response = client.post(list_url(org), {"name": "API", "slug": "api"})
        assert response.status_code == 201

    def test_patch_keeping_own_slug_is_not_a_duplicate(self, client, org):
        service = ServiceFactory(organization=org, slug="api")
        response = client.patch(detail_url(service), {"slug": "api"})
        assert response.status_code == 200

    def test_patch_to_taken_slug_is_400(self, client, org):
        ServiceFactory(organization=org, slug="api")
        service = ServiceFactory(organization=org, slug="web")
        response = client.patch(detail_url(service), {"slug": "api"})
        assert error_fields(response) == {"slug"}

    def test_race_on_slug_is_400_not_500(self, client, org, monkeypatch):
        # Simulate two requests that both passed the duplicate check: skip the
        # check, so only the DB unique constraint is left to catch it.
        ServiceFactory(organization=org, slug="api")
        monkeypatch.setattr(ServiceSerializer, "_slug_taken", lambda self, slug: False)
        response = client.post(list_url(org), {"name": "API", "slug": "api"})
        assert error_fields(response) == {"slug"}
        assert Service.objects.filter(organization=org).count() == 1

    # -- no deactivating with open incidents ----------------------------------

    @pytest.mark.parametrize(
        "status", [Incident.Status.TRIGGERED, Incident.Status.ACKNOWLEDGED]
    )
    def test_cannot_deactivate_with_open_incidents(self, client, org, status):
        now = timezone.now()
        incident = IncidentFactory(
            service__organization=org,
            status=status,
            triggered_at=now,
            acknowledged_at=now if status == "acknowledged" else None,
        )
        response = client.patch(detail_url(incident.service), {"is_active": False})
        assert error_fields(response) == {"is_active"}
        incident.service.refresh_from_db()
        assert incident.service.is_active is True

    def test_can_deactivate_with_only_resolved_incidents(self, client, org):
        incident = IncidentFactory(
            service__organization=org,
            **resolved(),
        )
        response = client.patch(detail_url(incident.service), {"is_active": False})
        assert response.status_code == 200

    def test_other_edits_allowed_with_open_incidents(self, client, org):
        incident = IncidentFactory(service__organization=org)
        response = client.patch(detail_url(incident.service), {"description": "x"})
        assert response.status_code == 200


class TestRetrieveUpdateDelete:
    def test_retrieve(self, client, org):
        service = ServiceFactory(organization=org, name="API")
        response = client.get(detail_url(service))
        assert response.status_code == 200
        assert response.json()["id"] == str(service.pk)

    def test_patch_updates_only_sent_fields(self, client, org):
        service = ServiceFactory(organization=org, name="API", slug="api")
        response = client.patch(detail_url(service), {"is_active": False})
        assert response.status_code == 200
        service.refresh_from_db()
        assert service.is_active is False
        assert service.slug == "api"

    def test_delete(self, client, org):
        service = ServiceFactory(organization=org)
        assert client.delete(detail_url(service)).status_code == 204
        assert not Service.objects.filter(pk=service.pk).exists()

    def test_delete_with_incidents_is_409(self, client, org):
        incident = IncidentFactory(
            service__organization=org,
            **resolved(),
        )
        response = client.delete(detail_url(incident.service))
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "conflict"
        assert "Deactivate" in response.json()["error"]["message"]
        assert Service.objects.filter(pk=incident.service.pk).exists()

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
