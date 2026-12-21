from datetime import date, time, timedelta

import factory
from django.utils import timezone
from factory.django import DjangoModelFactory

from apps.accounts.tests.factories import UserFactory
from apps.organizations.tests.factories import OrganizationFactory
from apps.schedules.models import RotationMember, Schedule, ScheduleOverride


class ScheduleFactory(DjangoModelFactory):
    """ScheduleFactory(rotation=[alice, bob]) also creates the rotation."""

    class Meta:
        model = Schedule
        skip_postgeneration_save = True

    organization = factory.SubFactory(OrganizationFactory)
    name = factory.Sequence(lambda n: f"Schedule {n}")
    timezone = "UTC"
    rotation_start = date(2027, 1, 4)
    handoff_time = time(9, 0)
    shift_days = 7

    @factory.post_generation
    def rotation(self, create, users, **kwargs):
        for position, user in enumerate(users or []):
            RotationMember.objects.create(schedule=self, user=user, position=position)


class ScheduleOverrideFactory(DjangoModelFactory):
    class Meta:
        model = ScheduleOverride

    schedule = factory.SubFactory(ScheduleFactory)
    user = factory.SubFactory(UserFactory)
    start = factory.LazyFunction(timezone.now)
    end = factory.LazyAttribute(lambda o: o.start + timedelta(hours=8))
