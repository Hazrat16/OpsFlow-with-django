"""Phase 4.5: invitations."""

import re
from datetime import timedelta

import pytest
from django.core import mail
from django.db import IntegrityError, transaction
from django.urls import reverse
from django.utils import timezone

from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Invitation, Membership
from apps.organizations.services import hash_token

from .factories import InvitationFactory, MembershipFactory, OrganizationFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role
ACCEPT = reverse("invitation-accept")


def list_url(org):
    return reverse("invitation-list", kwargs={"org_slug": org.slug})


def detail_url(invitation):
    return reverse(
        "invitation-detail",
        kwargs={"org_slug": invitation.organization.slug, "pk": invitation.pk},
    )


@pytest.fixture
def admin():
    return MembershipFactory(role=Role.ADMIN)


@pytest.fixture
def org(admin):
    return admin.organization


@pytest.fixture
def client(api_client, admin):
    api_client.force_authenticate(admin.user)
    return api_client


def token_from_email(message) -> str:
    return re.search(r"#token=(\S+)", message.body).group(1)


class TestCreate:
    def invite(self, client, org, **overrides):
        return client.post(
            list_url(org),
            {"email": "new@example.com", "role": "responder", **overrides},
        )

    def test_creates_and_emails_after_commit(
        self, client, org, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True) as callbacks:
            response = self.invite(client, org)
        assert response.status_code == 201
        assert len(callbacks) == 1  # sending was deferred to on_commit
        assert len(mail.outbox) == 1
        message = mail.outbox[0]
        assert message.to == ["new@example.com"]
        assert org.name in message.subject
        assert "http://localhost:3000/invitations/accept#token=" in message.body

    def test_only_the_hash_is_stored_and_token_never_returned(
        self, client, org, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            response = self.invite(client, org)
        token = token_from_email(mail.outbox[0])
        invitation = Invitation.objects.get()
        assert invitation.token_hash == hash_token(token)
        assert invitation.token_hash != token
        assert token not in response.content.decode()
        assert set(response.json()) == {
            "id",
            "email",
            "role",
            "invited_by_email",
            "expires_at",
            "created_at",
        }

    def test_no_email_if_nothing_is_committed(self, client, org):
        # Without django_capture_on_commit_callbacks the test transaction
        # never commits, so on_commit callbacks never run: nothing is sent.
        self.invite(client, org)
        assert mail.outbox == []

    def test_email_is_lowercased(self, client, org):
        response = self.invite(client, org, email="New@Example.COM")
        assert response.json()["email"] == "new@example.com"

    def test_cannot_invite_an_owner(self, client, org):
        response = self.invite(client, org, role="owner")
        assert response.status_code == 400
        assert set(response.json()["error"]["details"]) == {"role"}

    def test_cannot_invite_an_existing_member(self, client, org):
        MembershipFactory(organization=org, user__email="member@example.com")
        response = self.invite(client, org, email="MEMBER@example.com")
        assert response.status_code == 400

    def test_one_pending_invite_per_email(self, client, org):
        assert self.invite(client, org).status_code == 201
        response = self.invite(client, org, email="NEW@example.com")
        assert response.status_code == 400

    def test_expired_pending_invite_is_replaced(self, client, org):
        old = InvitationFactory(
            organization=org,
            email="new@example.com",
            expires_at=timezone.now() - timedelta(minutes=1),
        )
        assert self.invite(client, org).status_code == 201
        assert not Invitation.objects.filter(pk=old.pk).exists()

    def test_accepted_invite_does_not_block_a_new_one(self, client, org):
        InvitationFactory(
            organization=org, email="new@example.com", accepted_at=timezone.now()
        )
        assert self.invite(client, org).status_code == 201

    def test_db_enforces_one_pending_per_email(self, org):
        InvitationFactory(organization=org, email="a@example.com")
        with pytest.raises(IntegrityError), transaction.atomic():
            InvitationFactory(organization=org, email="A@example.com")


class TestListAndRevoke:
    def test_lists_only_pending_invites_of_this_org(self, client, org):
        pending = InvitationFactory(organization=org)
        InvitationFactory(organization=org, accepted_at=timezone.now())
        InvitationFactory()  # other org
        ids = [i["id"] for i in client.get(list_url(org)).json()["results"]]
        assert ids == [str(pending.pk)]

    def test_revoke_makes_the_link_useless(self, client, org, api_client):
        invitation = InvitationFactory(organization=org, token="t0k3n")
        assert client.delete(detail_url(invitation)).status_code == 204
        invitee = UserFactory(email=invitation.email)
        api_client.force_authenticate(invitee)
        assert api_client.post(ACCEPT, {"token": "t0k3n"}).status_code == 404


class TestAccept:
    @pytest.fixture
    def invitation(self):
        return InvitationFactory(
            email="invitee@example.com", role=Role.RESPONDER, token="t0k3n"
        )

    @pytest.fixture
    def invitee(self):
        return UserFactory(email="Invitee@example.com")  # case differs: still a match

    @pytest.fixture
    def as_invitee(self, api_client, invitee):
        api_client.force_authenticate(invitee)
        return api_client

    def test_accept_creates_membership(self, as_invitee, invitation, invitee):
        response = as_invitee.post(ACCEPT, {"token": "t0k3n"})
        assert response.status_code == 201
        assert response.json() == {
            "id": str(invitation.organization.pk),
            "name": invitation.organization.name,
            "slug": invitation.organization.slug,
            "role": "responder",
        }
        membership = Membership.objects.get(user=invitee)
        assert membership.organization == invitation.organization
        invitation.refresh_from_db()
        assert invitation.accepted_at is not None

    def test_token_can_be_used_once(self, as_invitee, invitation):
        as_invitee.post(ACCEPT, {"token": "t0k3n"})
        response = as_invitee.post(ACCEPT, {"token": "t0k3n"})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "invitation_used"

    def test_expired_is_410(self, as_invitee, invitation):
        invitation.expires_at = timezone.now() - timedelta(seconds=1)
        invitation.save()
        response = as_invitee.post(ACCEPT, {"token": "t0k3n"})
        assert response.status_code == 410
        assert response.json()["error"]["code"] == "invitation_expired"

    def test_wrong_email_is_403_and_does_not_reveal_the_address(
        self, api_client, invitation
    ):
        api_client.force_authenticate(UserFactory(email="someone-else@example.com"))
        response = api_client.post(ACCEPT, {"token": "t0k3n"})
        assert response.status_code == 403
        assert "invitee@" not in response.content.decode()
        assert not Membership.objects.filter(
            organization=invitation.organization
        ).exists()

    def test_unknown_token_is_404(self, as_invitee, invitation):
        assert as_invitee.post(ACCEPT, {"token": "nope"}).status_code == 404

    def test_already_a_member_is_409(self, as_invitee, invitation, invitee):
        MembershipFactory(organization=invitation.organization, user=invitee)
        response = as_invitee.post(ACCEPT, {"token": "t0k3n"})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "already_member"

    def test_anonymous_is_401(self, api_client, invitation):
        assert api_client.post(ACCEPT, {"token": "t0k3n"}).status_code == 401

    def test_end_to_end_from_the_email(
        self, client, org, api_client, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            client.post(list_url(org), {"email": "e2e@example.com", "role": "viewer"})
        token = token_from_email(mail.outbox[0])
        newcomer = UserFactory(email="e2e@example.com")
        api_client.force_authenticate(newcomer)
        assert api_client.post(ACCEPT, {"token": token}).status_code == 201
        assert Membership.objects.get(user=newcomer, organization=org).role == "viewer"


def test_another_orgs_invitation_through_my_org_url_is_404(client, org):
    foreign = InvitationFactory(organization=OrganizationFactory())
    url = reverse("invitation-detail", kwargs={"org_slug": org.slug, "pk": foreign.pk})
    assert client.delete(url).status_code == 404
    assert Invitation.objects.filter(pk=foreign.pk).exists()
