"""Incidents over HTTP (5.1–5.4). Role checks live in test_rbac.py; this
file is about behaviour, response shapes and query counts."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.incidents import services
from apps.incidents.models import Incident
from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory
from apps.services.tests.factories import ServiceFactory

from .factories import IncidentFactory

pytestmark = pytest.mark.django_db
Status = Incident.Status
Role = Membership.Role


def list_url(org):
    return reverse("incident-list", kwargs={"org_slug": org.slug})


def detail_url(incident, name="incident-detail"):
    return reverse(
        name, kwargs={"org_slug": incident.organization.slug, "number": incident.number}
    )


def child_url(incident, name):
    return reverse(
        name,
        kwargs={
            "org_slug": incident.organization.slug,
            "incident_number": incident.number,
        },
    )


def numbers(response):
    assert response.status_code == 200, response.json()
    return [row["number"] for row in response.json()["results"]]


# -- list ------------------------------------------------------------------------


class TestList:
    def test_shape(self, as_responder, incident, responder):
        [row] = as_responder.get(list_url(incident.organization)).json()["results"]
        assert row["number"] == 1
        assert row["status"] == "triggered"
        assert row["service"] == {
            "id": str(incident.service_id),
            "name": "Payments API",
            "slug": incident.service.slug,
        }
        assert row["assignee"] is None
        assert row["created_by"]["email"] == responder.email
        assert "password" not in row["created_by"]

    def test_newest_first(self, as_responder, service):
        now = timezone.now()
        for hours_ago in (3, 1, 2):
            IncidentFactory(
                service=service, triggered_at=now - timedelta(hours=hours_ago)
            )
        # numbers 1, 2, 3 were triggered 3h, 1h, 2h ago
        assert numbers(as_responder.get(list_url(service.organization))) == [2, 3, 1]

    def test_only_this_orgs_incidents(self, as_responder, org, incident):
        IncidentFactory()  # another org
        assert numbers(as_responder.get(list_url(org))) == [1]

    def test_query_count_does_not_grow_with_rows(
        self, as_responder, org, service, django_assert_num_queries
    ):
        # 20 incidents, each with a different assignee and creator: without
        # select_related that's 1 + 20 × 3 queries.
        for _ in range(20):
            user = MembershipFactory(organization=org).user
            IncidentFactory(service=service, assignee=user, created_by=user)
        with django_assert_num_queries(2):  # membership + incidents (JOINed)
            response = as_responder.get(list_url(org))
        assert len(response.json()["results"]) == 20


class TestFilters:
    @pytest.fixture
    def three(self, service, responder):
        # One `now` for every timestamp: the DB checks need ack/resolve times
        # >= triggered_at, and a later timezone.now() default would break that.
        now = timezone.now()
        triggered = IncidentFactory(service=service, severity="sev1")
        acked = IncidentFactory(
            service=service,
            status=Status.ACKNOWLEDGED,
            triggered_at=now,
            acknowledged_at=now,
            assignee=responder,
            title="Disk full on db-2",
        )
        resolved = IncidentFactory(
            service=ServiceFactory(organization=service.organization),
            status=Status.RESOLVED,
            triggered_at=now,
            resolved_at=now,
        )
        return triggered, acked, resolved

    def get(self, client, org, query):
        return client.get(list_url(org) + "?" + query)

    def test_status_is_repeatable(self, as_responder, org, three):
        response = self.get(as_responder, org, "status=triggered&status=acknowledged")
        assert sorted(numbers(response)) == [1, 2]

    def test_severity(self, as_responder, org, three):
        assert numbers(self.get(as_responder, org, "severity=sev1")) == [1]

    def test_service(self, as_responder, org, three):
        query = f"service={three[2].service_id}"
        assert numbers(self.get(as_responder, org, query)) == [3]

    @pytest.mark.parametrize(("value", "expected"), [("me", [2]), ("none", [1, 3])])
    def test_assignee_keywords(self, as_responder, org, three, value, expected):
        assert (
            sorted(numbers(self.get(as_responder, org, f"assignee={value}")))
            == expected
        )

    def test_assignee_by_id(self, as_responder, org, three, responder):
        assert numbers(self.get(as_responder, org, f"assignee={responder.pk}")) == [2]

    def test_search_title(self, as_responder, org, three):
        assert numbers(self.get(as_responder, org, "search=disk")) == [2]

    def test_ordering(self, as_responder, org, three):
        assert numbers(self.get(as_responder, org, "ordering=number")) == [1, 2, 3]

    @pytest.mark.parametrize(
        ("query", "field"),
        [
            ("status=open", "status"),
            ("severity=sev9", "severity"),
            ("service=abc", "service"),
            ("assignee=bob", "assignee"),
        ],
    )
    def test_bad_values_are_400_not_ignored(
        self, as_responder, org, three, query, field
    ):
        response = self.get(as_responder, org, query)
        assert response.status_code == 400
        assert field in response.json()["error"]["details"]


# -- create, retrieve, edit --------------------------------------------------------


class TestCreate:
    def test_creates_with_the_next_number(
        self, as_responder, incident, service, responder
    ):
        response = as_responder.post(
            list_url(service.organization),
            {"service": str(service.pk), "title": "Checkout 500s", "severity": "sev1"},
        )
        assert response.status_code == 201, response.json()
        body = response.json()
        assert body["number"] == 2
        assert body["status"] == "triggered"
        assert body["created_by"]["id"] == str(responder.pk)
        assert Incident.objects.get(number=2).events.get().kind == "triggered"

    def test_status_and_timestamps_in_the_body_are_ignored(self, as_responder, service):
        response = as_responder.post(
            list_url(service.organization),
            {
                "service": str(service.pk),
                "title": "x",
                "status": "resolved",
                "resolved_at": timezone.now().isoformat(),
                "number": 99,
            },
        )
        assert response.status_code == 201
        assert (response.json()["status"], response.json()["number"]) == (
            "triggered",
            1,
        )

    def test_another_orgs_service_id_is_rejected(self, as_responder, org):
        response = as_responder.post(
            list_url(org), {"service": str(ServiceFactory().pk), "title": "x"}
        )
        assert response.status_code == 400
        assert "service" in response.json()["error"]["details"]
        assert not Incident.objects.exists()

    def test_inactive_service(self, as_responder, service):
        service.is_active = False
        service.save()
        response = as_responder.post(
            list_url(service.organization), {"service": str(service.pk), "title": "x"}
        )
        assert response.status_code == 400
        assert response.json()["error"]["details"]["service"] == [
            "This service is inactive."
        ]

    def test_assignee_must_be_a_responder_here(self, as_responder, service):
        response = as_responder.post(
            list_url(service.organization),
            {
                "service": str(service.pk),
                "title": "x",
                "assignee": str(UserFactory().pk),
            },
        )
        assert response.status_code == 400
        assert "assignee" in response.json()["error"]["details"]

    def test_title_required(self, as_responder, service):
        response = as_responder.post(
            list_url(service.organization), {"service": str(service.pk)}
        )
        assert response.status_code == 400
        assert "title" in response.json()["error"]["details"]


class TestRetrieveAndEdit:
    def test_by_number(self, as_responder, incident, django_assert_num_queries):
        with django_assert_num_queries(2):
            response = as_responder.get(detail_url(incident))
        assert response.json()["id"] == str(incident.pk)

    def test_number_is_per_org(self, as_responder, incident):
        """#1 exists in both orgs: through my org I get mine; a number that
        only exists in another org is a 404."""
        other = IncidentFactory()
        IncidentFactory(service=other.service)  # other org's #2
        assert as_responder.get(detail_url(incident)).json()["id"] == str(incident.pk)
        url = reverse(
            "incident-detail",
            kwargs={"org_slug": incident.organization.slug, "number": 2},
        )
        assert as_responder.get(url).status_code == 404

    def test_patch_edits_and_records(self, as_responder, incident):
        response = as_responder.patch(detail_url(incident), {"severity": "sev1"})
        assert response.status_code == 200
        assert response.json()["severity"] == "sev1"
        assert incident.events.filter(kind="updated").count() == 1

    def test_patch_cant_change_status(self, as_responder, incident):
        as_responder.patch(detail_url(incident), {"status": "resolved"})
        assert Incident.objects.get(pk=incident.pk).status == Status.TRIGGERED

    def test_no_put_no_delete(self, as_responder, incident):
        assert as_responder.put(detail_url(incident), {}).status_code == 405
        assert as_responder.delete(detail_url(incident)).status_code == 405


# -- actions ---------------------------------------------------------------------


class TestActions:
    def test_acknowledge_then_resolve(self, as_responder, incident):
        ack = as_responder.post(detail_url(incident, "incident-acknowledge"))
        assert ack.status_code == 200
        assert ack.json()["status"] == "acknowledged"
        assert ack.json()["acknowledged_at"] is not None

        resolved = as_responder.post(detail_url(incident, "incident-resolve"))
        assert resolved.json()["status"] == "resolved"

    def test_illegal_transition_is_409(self, as_responder, incident):
        as_responder.post(detail_url(incident, "incident-resolve"))
        response = as_responder.post(detail_url(incident, "incident-acknowledge"))
        assert response.status_code == 409
        assert response.json()["error"] == {
            "code": "invalid_transition",
            "message": "Can't acknowledge an incident that is resolved.",
            "details": {},
        }

    def test_assign(self, as_responder, incident, responder):
        url = detail_url(incident, "incident-assign")
        response = as_responder.post(url, {"assignee": str(responder.pk)})
        assert response.status_code == 200
        assert response.json()["assignee"]["id"] == str(responder.pk)
        assert as_responder.post(url, {"assignee": None}).json()["assignee"] is None

    def test_assign_needs_the_field(self, as_responder, incident):
        # An empty body must not mean "unassign".
        response = as_responder.post(detail_url(incident, "incident-assign"), {})
        assert response.status_code == 400
        assert "assignee" in response.json()["error"]["details"]


# -- comments and timeline (5.3) -----------------------------------------------------


class TestComments:
    def test_create_and_list(self, as_responder, incident, responder):
        url = child_url(incident, "incident-comments")
        created = as_responder.post(url, {"body": "Rolling back deploy 412"})
        assert created.status_code == 201, created.json()
        assert created.json()["author"]["id"] == str(responder.pk)
        as_responder.post(url, {"body": "Rollback done"})

        bodies = [c["body"] for c in as_responder.get(url).json()["results"]]
        assert bodies == ["Rolling back deploy 412", "Rollback done"]  # oldest first

    def test_blank_body(self, as_responder, incident):
        response = as_responder.post(
            child_url(incident, "incident-comments"), {"body": "  "}
        )
        assert response.status_code == 400

    def test_comments_on_another_incident_dont_show(
        self, as_responder, incident, service
    ):
        other = IncidentFactory(service=service)
        services.add_comment(incident=other, author=None, body="elsewhere")
        assert (
            as_responder.get(child_url(incident, "incident-comments")).json()["results"]
            == []
        )

    @pytest.mark.parametrize("name", ["incident-comments", "incident-timeline"])
    def test_another_orgs_incident_number_is_404(self, as_responder, incident, name):
        """I'm a member of my org (which has #1). Another org has #1 and #2.
        /orgs/<mine>/incidents/2/... must not reach their #2, for reading
        or, worse, for writing a comment into their org."""
        theirs = IncidentFactory()
        theirs_2 = IncidentFactory(service=theirs.service)
        url = reverse(
            name, kwargs={"org_slug": incident.organization.slug, "incident_number": 2}
        )
        assert as_responder.get(url).status_code == 404
        if name == "incident-comments":
            assert as_responder.post(url, {"body": "hi"}).status_code == 404
            assert not theirs_2.comments.exists()

    def test_unknown_incident_is_404(self, as_responder, incident):
        url = reverse(
            "incident-comments",
            kwargs={"org_slug": incident.organization.slug, "incident_number": 99},
        )
        assert as_responder.get(url).status_code == 404


class TestTimeline:
    def test_full_story(
        self, as_responder, incident, responder, django_assert_num_queries
    ):
        as_responder.post(detail_url(incident, "incident-acknowledge"))
        as_responder.post(
            child_url(incident, "incident-comments"), {"body": "Found it"}
        )
        as_responder.post(detail_url(incident, "incident-resolve"))

        with django_assert_num_queries(3):  # membership, incident, events + actors
            response = as_responder.get(child_url(incident, "incident-timeline"))
        events = response.json()["results"]
        assert [e["kind"] for e in events] == [
            "triggered",
            "acknowledged",
            "commented",
            "resolved",
        ]
        assert events[1]["actor"]["id"] == str(responder.pk)
        assert events[3]["data"] == {"from": "acknowledged"}

    def test_timeline_is_read_only(self, as_responder, incident):
        url = child_url(incident, "incident-timeline")
        assert as_responder.post(url, {"kind": "resolved"}).status_code == 405
