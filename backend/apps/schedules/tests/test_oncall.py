"""Step 6.2: who is on call. Times are written as UTC instants; comments
give the local time.

Europe/Berlin in 2027: DST starts Sun 28 Mar (02:00 CET → 03:00 CEST) and
ends Sun 31 Oct (03:00 CEST → 02:00 CET). CET = UTC+1, CEST = UTC+2.
"""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from apps.organizations.models import Membership
from apps.organizations.tests.factories import MembershipFactory, OrganizationFactory
from apps.schedules.oncall import on_call_at, shift_at

from .factories import ScheduleFactory, ScheduleOverrideFactory

pytestmark = pytest.mark.django_db
Role = Membership.Role


def utc(*args):
    return datetime(*args, tzinfo=UTC)


@pytest.fixture
def org():
    return OrganizationFactory()


@pytest.fixture
def people(org):
    return [
        MembershipFactory(organization=org, role=Role.RESPONDER).user for _ in range(3)
    ]


class TestRotation:
    def test_takes_turns_in_order_and_wraps(self, org, people):
        # Weekly, Mondays 09:00 UTC, from Mon 4 Jan 2027.
        schedule = ScheduleFactory(organization=org, rotation=people)
        weeks = [
            on_call_at(schedule, utc(2027, 1, 4, 12) + timedelta(weeks=w)).user
            for w in range(4)
        ]
        assert weeks == [people[0], people[1], people[2], people[0]]

    def test_handoff_is_exactly_at_handoff_time(self, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        assert on_call_at(schedule, utc(2027, 1, 11, 8, 59, 59)).user == people[0]
        assert on_call_at(schedule, utc(2027, 1, 11, 9, 0)).user == people[1]

    def test_reports_the_shift_bounds(self, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        result = on_call_at(schedule, utc(2027, 1, 13))
        assert (result.source, result.start, result.end) == (
            "rotation",
            utc(2027, 1, 11, 9),
            utc(2027, 1, 18, 9),
        )

    def test_nobody_before_the_rotation_starts(self, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        result = on_call_at(
            schedule, utc(2027, 1, 4, 8)
        )  # 1 h before the first handoff
        assert (result.user, result.source) == (None, "none")

    def test_nobody_with_an_empty_rotation(self, org):
        assert (
            on_call_at(ScheduleFactory(organization=org), utc(2027, 2, 1)).user is None
        )

    def test_people_who_left_the_org_are_skipped(self, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        Membership.objects.filter(user=people[1]).delete()
        weeks = [
            on_call_at(schedule, utc(2027, 1, 4, 12) + timedelta(weeks=w)).user
            for w in range(2)
        ]
        assert weeks == [people[0], people[2]]

    def test_local_handoff_time_in_another_timezone(self, org, people):
        # Daily at 09:00 New York (UTC-5 in January) = 14:00 UTC.
        schedule = ScheduleFactory(
            organization=org, rotation=people, timezone="America/New_York", shift_days=1
        )
        assert on_call_at(schedule, utc(2027, 1, 5, 13, 59)).user == people[0]
        assert on_call_at(schedule, utc(2027, 1, 5, 14, 0)).user == people[1]


class TestDaylightSaving:
    @pytest.fixture
    def berlin_daily(self, org, people):
        return ScheduleFactory(
            organization=org,
            rotation=people[:2],
            timezone="Europe/Berlin",
            rotation_start=date(2027, 3, 1),
            shift_days=1,
        )

    def test_spring_forward_handoff_stays_at_0900_local(self, berlin_daily):
        # Sat 27 Mar 09:00 CET = 08:00 UTC; Sun 28 Mar 09:00 CEST = 07:00 UTC.
        shift = shift_at(berlin_daily, utc(2027, 3, 27, 12))
        assert (shift.start, shift.end) == (utc(2027, 3, 27, 8), utc(2027, 3, 28, 7))
        assert shift.end - shift.start == timedelta(hours=23)

    def test_spring_forward_who_is_on_call(self, berlin_daily, people):
        # 07:30 UTC on 28 Mar is 09:30 in Berlin: the new shift has begun.
        # Counting 24-hour blocks in UTC would still say "yesterday's person"
        # until 08:00 UTC.
        before = on_call_at(berlin_daily, utc(2027, 3, 28, 6, 59)).user
        after = on_call_at(berlin_daily, utc(2027, 3, 28, 7, 30)).user
        assert before != after

    def test_fall_back_shift_is_25_hours(self, org, people):
        schedule = ScheduleFactory(
            organization=org,
            rotation=people,
            timezone="Europe/Berlin",
            rotation_start=date(2027, 10, 1),
            shift_days=1,
        )
        shift = shift_at(schedule, utc(2027, 10, 30, 12))
        # Sat 30 Oct 09:00 CEST = 07:00 UTC; Sun 31 Oct 09:00 CET = 08:00 UTC.
        assert (shift.start, shift.end) == (utc(2027, 10, 30, 7), utc(2027, 10, 31, 8))
        assert shift.end - shift.start == timedelta(hours=25)

    def test_weekly_shift_across_the_change_is_one_hour_short(self, org, people):
        schedule = ScheduleFactory(
            organization=org,
            rotation=people,
            timezone="Europe/Berlin",
            rotation_start=date(2027, 3, 22),  # a Monday
        )
        shift = shift_at(schedule, utc(2027, 3, 25))
        assert shift.end - shift.start == timedelta(days=7) - timedelta(hours=1)

    def test_handoff_in_the_skipped_hour_moves_an_hour_later(self, org, people):
        # 02:30 doesn't exist in Berlin on 28 Mar; zoneinfo reads it as
        # 03:30 CEST (01:30 UTC). Documented, not an error.
        schedule = ScheduleFactory(
            organization=org,
            rotation=people,
            timezone="Europe/Berlin",
            rotation_start=date(2027, 3, 1),
            handoff_time=time(2, 30),
            shift_days=1,
        )
        shift = shift_at(schedule, utc(2027, 3, 28, 12))
        assert shift.start == utc(2027, 3, 28, 1, 30)


class TestOverrides:
    def test_override_wins_over_the_rotation(self, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        ScheduleOverrideFactory(
            schedule=schedule,
            user=people[2],
            start=utc(2027, 1, 5),
            end=utc(2027, 1, 6),
        )
        result = on_call_at(schedule, utc(2027, 1, 5, 12))
        assert (result.user, result.source) == (people[2], "override")
        assert (result.start, result.end) == (utc(2027, 1, 5), utc(2027, 1, 6))
        # the end is exclusive: back to the rotation
        assert on_call_at(schedule, utc(2027, 1, 6)).user == people[0]

    def test_newest_overlapping_override_wins(self, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        ScheduleOverrideFactory(
            schedule=schedule,
            user=people[1],
            start=utc(2027, 1, 5),
            end=utc(2027, 1, 8),
        )
        ScheduleOverrideFactory(
            schedule=schedule,
            user=people[2],
            start=utc(2027, 1, 6),
            end=utc(2027, 1, 7),
        )
        assert on_call_at(schedule, utc(2027, 1, 6, 12)).user == people[2]
        assert on_call_at(schedule, utc(2027, 1, 7, 12)).user == people[1]

    def test_override_by_someone_who_left_is_ignored(self, org, people):
        schedule = ScheduleFactory(organization=org, rotation=people)
        ScheduleOverrideFactory(
            schedule=schedule,
            user=people[2],
            start=utc(2027, 1, 5),
            end=utc(2027, 1, 6),
        )
        Membership.objects.filter(user=people[2]).delete()
        assert on_call_at(schedule, utc(2027, 1, 5, 12)).user == people[0]

    def test_override_on_an_empty_rotation(self, org, people):
        schedule = ScheduleFactory(organization=org)
        ScheduleOverrideFactory(
            schedule=schedule,
            user=people[0],
            start=utc(2027, 1, 5),
            end=utc(2027, 1, 6),
        )
        assert on_call_at(schedule, utc(2027, 1, 5, 1)).user == people[0]


def test_two_queries(org, people, django_assert_num_queries):
    schedule = ScheduleFactory(organization=org, rotation=people)
    with django_assert_num_queries(2):  # overrides, rotation (with users)
        on_call_at(schedule, utc(2027, 1, 20))
