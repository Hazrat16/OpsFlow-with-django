import pytest
from django.db import IntegrityError, transaction

from apps.accounts.tests.factories import UserFactory
from apps.escalation.models import EscalationRule
from apps.schedules.tests.factories import ScheduleFactory

from .factories import EscalationPolicyFactory

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("targets", ["both", "neither"])
def test_exactly_one_target_is_enforced_by_the_database(targets):
    policy = EscalationPolicyFactory()
    kwargs = {
        "both": {"target_user": UserFactory(), "target_schedule": ScheduleFactory()},
        "neither": {},
    }[targets]
    with (
        pytest.raises(IntegrityError, match="escalation_rule_exactly_one_target"),
        transaction.atomic(),
    ):
        EscalationRule.objects.create(policy=policy, level=0, delay_minutes=5, **kwargs)


def test_one_rule_per_level():
    user = UserFactory()
    policy = EscalationPolicyFactory(targets=[user])
    with (
        pytest.raises(IntegrityError, match="escalation_rule_unique_level"),
        transaction.atomic(),
    ):
        EscalationRule.objects.create(
            policy=policy, level=0, delay_minutes=5, target_user=user
        )


@pytest.mark.parametrize("delay", [0, 24 * 60 + 1])
def test_delay_range(delay):
    with (
        pytest.raises(IntegrityError, match="escalation_rule_delay_range"),
        transaction.atomic(),
    ):
        EscalationRule.objects.create(
            policy=EscalationPolicyFactory(),
            level=0,
            delay_minutes=delay,
            target_user=UserFactory(),
        )
