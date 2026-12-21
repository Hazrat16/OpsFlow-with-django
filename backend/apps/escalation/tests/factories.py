import factory
from factory.django import DjangoModelFactory

from apps.escalation.models import EscalationPolicy, EscalationRule
from apps.organizations.tests.factories import OrganizationFactory
from apps.schedules.models import Schedule


class EscalationPolicyFactory(DjangoModelFactory):
    """EscalationPolicyFactory(targets=[alice, schedule, bob], delay=5) adds one
    rule per target, in order (a User or a Schedule)."""

    class Meta:
        model = EscalationPolicy
        skip_postgeneration_save = True

    organization = factory.SubFactory(OrganizationFactory)
    name = factory.Sequence(lambda n: f"Policy {n}")

    @factory.post_generation
    def targets(self, create, targets, delay=5, **kwargs):
        for level, target in enumerate(targets or []):
            is_schedule = isinstance(target, Schedule)
            EscalationRule.objects.create(
                policy=self,
                level=level,
                delay_minutes=delay,
                target_schedule=target if is_schedule else None,
                target_user=None if is_schedule else target,
            )
