import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory
from apps.organizations.models import Membership, Organization

from .factories import MembershipFactory, OrganizationFactory

pytestmark = pytest.mark.django_db


class TestOrganization:
    def test_str_is_name(self):
        assert str(OrganizationFactory.build(name="Acme")) == "Acme"

    def test_slug_is_unique(self):
        OrganizationFactory(slug="acme")
        with pytest.raises(IntegrityError), transaction.atomic():
            OrganizationFactory(slug="acme")

    def test_db_rejects_uppercase_slug(self):
        with pytest.raises(IntegrityError), transaction.atomic():
            OrganizationFactory(slug="Acme")

    def test_validation_reports_uppercase_slug(self):
        with pytest.raises(ValidationError, match="lowercase"):
            OrganizationFactory.build(slug="Acme").full_clean()

    def test_timestamps(self):
        org = OrganizationFactory()
        created, updated = org.created_at, org.updated_at
        assert created is not None and created.tzinfo is not None

        org.name = "Renamed"
        org.save()
        org.refresh_from_db()  # re-read from Postgres, not the Python object
        assert org.created_at == created
        assert org.updated_at > updated


class TestMembership:
    def test_default_role_is_least_privilege(self):
        membership = Membership.objects.create(
            organization=OrganizationFactory(), user=UserFactory()
        )
        assert membership.role == Membership.Role.VIEWER

    def test_user_cannot_join_same_org_twice(self):
        membership = MembershipFactory()
        with pytest.raises(IntegrityError), transaction.atomic():
            MembershipFactory(
                organization=membership.organization, user=membership.user
            )

    def test_validation_reports_duplicate_membership(self):
        membership = MembershipFactory()
        duplicate = MembershipFactory.build(
            organization=membership.organization, user=membership.user
        )
        with pytest.raises(ValidationError, match="already a member"):
            duplicate.full_clean()

    def test_user_can_belong_to_several_orgs(self):
        user = UserFactory()
        MembershipFactory(user=user)
        MembershipFactory(user=user)
        assert user.memberships.count() == 2

    def test_db_rejects_unknown_role(self):
        # objects.create() skips model validation, like a bug or raw SQL would.
        with pytest.raises(IntegrityError), transaction.atomic():
            MembershipFactory(role="superadmin")

    def test_validation_reports_unknown_role(self):
        with pytest.raises(ValidationError):
            MembershipFactory.build(
                organization=OrganizationFactory(),
                user=UserFactory(),
                role="superadmin",
            ).full_clean()


class TestRelationships:
    def test_members_and_organizations_shortcuts(self):
        org = OrganizationFactory()
        alice, bob = UserFactory(), UserFactory()
        MembershipFactory(organization=org, user=alice, role=Membership.Role.OWNER)
        MembershipFactory(organization=org, user=bob)

        assert set(org.members.all()) == {alice, bob}
        assert list(alice.organizations.all()) == [org]
        assert org.memberships.get(user=alice).role == Membership.Role.OWNER

    def test_deleting_org_deletes_memberships_but_not_users(self):
        membership = MembershipFactory()
        user_id = membership.user_id  # FK column value, no query needed

        membership.organization.delete()

        assert not Membership.objects.exists()
        assert User.objects.filter(pk=user_id).exists()

    def test_deleting_user_deletes_memberships_but_not_org(self):
        membership = MembershipFactory()
        org_id = membership.organization_id

        membership.user.delete()

        assert not Membership.objects.exists()
        assert Organization.objects.filter(pk=org_id).exists()
