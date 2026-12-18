"""Lesson 2 · Exercise 1 — classes, self, class vs instance attributes, dunders.

Run:  uv run python learning/lesson02/ex_01_classes.py
Rules: replace each `raise NotImplementedError`. Do NOT edit the checks.
"""


class Service:
    """A service that incidents are reported against (e.g. "payments-api").

    __init__(name, *, tier=3)
        - store `name` and `tier` on the instance
        - tier must be in VALID_TIERS, else raise ValueError(f"invalid tier: {tier}")
        - every instance gets its OWN empty `tags` list
    __repr__  -> Service(name='api', tier=1)     hint: f"{self.name!r}"
    __str__   -> api (tier 1)
    __eq__    -> equal when names match case-insensitively.
                 If `other` is not a Service, return NotImplemented (not False).
    __hash__  -> must agree with __eq__ (equal objects MUST have equal hashes)
    """

    VALID_TIERS = (1, 2, 3)  # class attribute: one tuple shared by all instances

    def __init__(self, name: str, *, tier: int = 3) -> None:
        raise NotImplementedError

    def __repr__(self) -> str:
        raise NotImplementedError

    def __str__(self) -> str:
        raise NotImplementedError

    def __eq__(self, other: object) -> bool:
        raise NotImplementedError

    def __hash__(self) -> int:
        raise NotImplementedError


class BuggyTeam:
    members = []  # intentional bug: leave this class as is

    def add(self, name: str) -> None:
        self.members.append(name)


# QUESTIONS — answer in comments here:
# 1. Run the BuggyTeam demo at the bottom. Why do the two teams share members?
#    How is this the same bug as `def add_tag(tag, tags=[])` from Lesson 1?
#
# 2. Django models declare fields as class attributes:
#        class Incident(models.Model):
#            title = models.CharField(max_length=200)
#    yet every Incident row has its own title. Guess how Django pulls that off.
#    (A guess is fine. We'll confirm it in Phase 2.)
#
# 3. Why return NotImplemented from __eq__ instead of False?
#    (Search "Python NotImplemented reflected operand".)


if __name__ == "__main__":
    api = Service("api", tier=1)
    assert repr(api) == "Service(name='api', tier=1)"
    assert str(api) == "api (tier 1)"
    assert f"{api}" == "api (tier 1)"  # f-strings call __str__
    assert [api] == [Service("API", tier=2)]  # list == uses __eq__ per element
    assert Service("api") != Service("web")  # != is derived from __eq__
    assert (Service("api") == "api") is False
    assert len({Service("api"), Service("API"), Service("web")}) == 2

    a, b = Service("a"), Service("b")
    a.tags.append("payments")
    assert b.tags == [], "tags leaked between instances"

    try:
        Service("x", tier=5)
    except ValueError as e:
        assert str(e) == "invalid tier: 5"
    else:
        raise AssertionError("tier 5 should be rejected")

    try:
        Service("x", 1)
    except TypeError:
        pass
    else:
        raise AssertionError("tier must be keyword-only")

    t1, t2 = BuggyTeam(), BuggyTeam()
    t1.add("alice")
    print("BuggyTeam demo, t2.members =", t2.members, "← why?")

    print("ex_01: all checks passed ✅")
