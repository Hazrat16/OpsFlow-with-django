from django.shortcuts import get_object_or_404

from .models import Organization


def get_org_for_member(org_slug: str, user) -> Organization:
    """The org with this slug, if `user` is a member of it. Otherwise 404.

    404 (not 403) for orgs you don't belong to, so the API never reveals
    whether another tenant's slug exists (ADR: cross-tenant access is 404).
    Phase 4.3 replaces this with a shared base view that also loads the role.
    """
    return get_object_or_404(Organization, slug=org_slug, memberships__user=user)
