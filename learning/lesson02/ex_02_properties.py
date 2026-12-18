"""Lesson 2 · Exercise 2 — @property, @classmethod, inheritance, super().

Run:  uv run python learning/lesson02/ex_02_properties.py
"""

from datetime import UTC, datetime, timedelta


class Incident:
    """__init__ is done for you. Read it, then implement the rest."""

    def __init__(self, title: str, *, created_at: datetime | None = None) -> None:
        self.title = title
        self._status = "triggered"  # leading _ = "internal, don't touch" (convention)
        self.created_at = created_at if created_at is not None else datetime.now(UTC)
        self.resolved_at: datetime | None = None

    @property
    def status(self) -> str:
        """Read-only: `inc.status` works, `inc.status = "x"` raises AttributeError.
        (You get that by defining NO setter.)"""
        raise NotImplementedError

    @property
    def is_open(self) -> bool:
        """True unless resolved."""
        raise NotImplementedError

    @property
    def duration(self) -> timedelta | None:
        """resolved_at - created_at, or None while unresolved."""
        raise NotImplementedError

    def resolve(self, *, at: datetime | None = None) -> None:
        """Mark resolved at `at` (default: now, in UTC).
        Resolving twice raises ValueError("already resolved")."""
        raise NotImplementedError

    @classmethod
    def from_dict(cls, data: dict):
        """Alternative constructor:
        {"title": "API slow", "created_at": "2026-12-16T09:30:00+00:00"}
        Parse the timestamp with datetime.fromisoformat.
        Must build `cls`, not `Incident`, so subclasses get their own type back.
        """
        raise NotImplementedError


class SecurityIncident(Incident):
    """Adds a keyword-only `cve` (default None).
    Pass everything else through to the parent with super().__init__(...).
    Don't copy any of the parent's logic.
    """

    def __init__(self, title: str, *, cve: str | None = None, **kwargs) -> None:
        raise NotImplementedError


if __name__ == "__main__":
    t0 = datetime(2026, 12, 16, 10, 0, tzinfo=UTC)
    inc = Incident("DB down", created_at=t0)
    assert inc.status == "triggered" and inc.is_open
    assert inc.duration is None

    try:
        inc.status = "resolved"
    except AttributeError:
        pass
    else:
        raise AssertionError("status must be read-only")

    inc.resolve(at=t0 + timedelta(minutes=42))
    assert inc.status == "resolved" and not inc.is_open
    assert inc.duration == timedelta(minutes=42)
    try:
        inc.resolve()
    except ValueError as e:
        assert str(e) == "already resolved"
    else:
        raise AssertionError("double resolve must fail")

    payload = {"title": "API slow", "created_at": "2026-12-16T09:30:00+00:00"}
    x = Incident.from_dict(payload)
    assert x.title == "API slow"
    assert x.created_at == datetime(2026, 12, 16, 9, 30, tzinfo=UTC)

    sec = SecurityIncident("Leaked key", cve="CVE-2026-0001", created_at=t0)
    assert sec.cve == "CVE-2026-0001" and sec.created_at == t0 and sec.is_open
    assert isinstance(sec, Incident)
    assert type(SecurityIncident.from_dict(payload)) is SecurityIncident

    fresh = Incident("x")
    assert fresh.created_at.tzinfo is not None, "timestamps must be timezone-aware"
    fresh.resolve()
    assert fresh.resolved_at is not None and fresh.resolved_at.tzinfo is not None

    print("ex_02: all checks passed ✅")
