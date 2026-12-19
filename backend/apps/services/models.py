from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

from apps.core.models import BaseModel


class Service(BaseModel):
    """Something that can break: "payments-api", "postgres-primary", "web".
    Incidents are always reported against a service."""

    organization = models.ForeignKey(
        "organizations.Organization",  # "app_label.Model" string: no import needed
        on_delete=models.CASCADE,
        related_name="services",
        db_index=False,  # covered by the (organization, slug) unique index
    )
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=50)  # unique per org, not globally
    description = models.TextField(
        blank=True
    )  # blank: allowed empty in forms/serializers
    # Retire a service instead of deleting it: its incidents keep their history.
    is_active = models.BooleanField(default=True)
    # escalation_policy FK arrives in Phase 6 (the model doesn't exist yet).

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "slug"],
                name="services_service_unique_org_slug",
                violation_error_message="This organization already has a service with this slug.",
            ),
            models.CheckConstraint(
                condition=Q(slug=Lower("slug")),
                name="services_service_slug_lowercase",
                violation_error_message="Slug must be lowercase.",
            ),
        ]

    def __str__(self) -> str:
        return self.name
