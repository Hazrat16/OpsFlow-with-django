"""Lesson 2 · Exercise 3 — Enums and dataclasses.

Run:  uv run python learning/lesson02/ex_03_dataclasses.py

Why: StrEnum is the mental model for Django's `TextChoices`, and dataclasses
are how you'll write plain value objects (DTOs, service-layer inputs) that
aren't database models.
"""

# ruff: noqa: F401, F821  (names you will define are undefined until you do)
from dataclasses import FrozenInstanceError, dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum

# TODO 1: class Severity(StrEnum) with members SEV1, SEV2, SEV3
#         whose values are "sev1", "sev2", "sev3".
#         Add a @property `is_critical` → True only for SEV1.


# TODO 2: a FROZEN dataclass `Shift` with fields:
#             engineer: str, start: datetime, end: datetime
#         - __post_init__: raise ValueError("shift must end after it starts")
#           if end <= start
#         - @property hours -> float   (timedelta has .total_seconds())
#         - def covers(self, moment: datetime) -> bool   start <= moment < end


# TODO 3: a regular (mutable) dataclass `Rotation` with fields:
#             name: str, shifts: list[Shift]  ← defaults to an empty list
#         - def on_call_at(self, moment) -> str | None
#           engineer of the first shift covering `moment`, else None.
#           Do it in one line with next(<generator>, None).

# QUESTION: try writing `shifts: list[Shift] = []` first. What happens, and
# why did the dataclass authors make that an error?


if __name__ == "__main__":
    assert Severity("sev1") is Severity.SEV1  # lookup by value
    assert Severity.SEV2 == "sev2"  # a StrEnum IS a str
    assert Severity.SEV1.is_critical and not Severity.SEV3.is_critical
    assert [s.value for s in Severity] == ["sev1", "sev2", "sev3"]
    try:
        Severity("sev9")
    except ValueError:
        pass
    else:
        raise AssertionError("unknown severity must fail")

    d = datetime(2026, 12, 16, tzinfo=UTC)
    s1 = Shift("alice", d, d + timedelta(hours=8))
    s2 = Shift("bob", d + timedelta(hours=8), d + timedelta(hours=16))
    assert s1 == Shift("alice", d, d + timedelta(hours=8))  # free __eq__
    assert len({s1, Shift("alice", d, d + timedelta(hours=8))}) == 1  # hashable
    assert repr(s1).startswith("Shift(engineer='alice'")  # free __repr__
    assert s1.hours == 8.0
    assert s1.covers(d) and not s1.covers(d + timedelta(hours=8))
    try:
        s1.engineer = "mallory"
    except FrozenInstanceError:
        pass
    else:
        raise AssertionError("Shift must be immutable")
    try:
        Shift("x", d, d)
    except ValueError as e:
        assert str(e) == "shift must end after it starts"
    else:
        raise AssertionError("zero-length shift must fail")

    r1, r2 = Rotation("primary"), Rotation("secondary")
    r1.shifts.extend([s1, s2])
    assert r2.shifts == [], "shifts leaked between rotations"
    assert r1.on_call_at(d + timedelta(hours=9)) == "bob"
    assert r1.on_call_at(d + timedelta(hours=20)) is None

    print("ex_03: all checks passed ✅")
