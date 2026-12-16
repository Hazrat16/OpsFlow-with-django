"""Lesson 1 · Exercise 1 — data model, mutability, truthiness.

Run:  uv run python learning/lesson01/ex_01_data_model.py
Rules: replace each `raise NotImplementedError` with your code.
       Do NOT edit the checks at the bottom.
"""


def dedupe_preserve_order(items: list) -> list:
    """Return a NEW list with duplicates removed, keeping first-seen order.

    JS equivalent you might write: [...new Set(items)]
    Constraint: O(n) — don't use `x in some_list` inside the loop.
    The input list must not be modified.
    """
    raise NotImplementedError


def merge_settings(defaults: dict, overrides: dict) -> dict:
    """Return a NEW dict = defaults updated with overrides,
    but SKIP any override whose value is None.

    JS equivalent: { ...defaults, ...Object.fromEntries(
                       Object.entries(overrides).filter(([, v]) => v !== null)) }
    Neither input may be mutated.
    Note: 0, "", False and [] are valid overrides — only None is skipped.
    """
    raise NotImplementedError


def add_tag(tag: str, tags: list | None = None) -> list:
    """Append `tag` to `tags` and return the list.
    If `tags` is not given, start from a fresh empty list EVERY call.

    Hint: the obvious signature `def add_tag(tag, tags=[])` has a famous bug.
    Figure out why before you write the body.
    """
    raise NotImplementedError


def describe(value) -> str:
    """Return "empty" if value is falsy, else "has data".
    Then answer in a comment: which of these differ from JavaScript?
        [], {}, "", "0", 0, None, "False"
    """
    raise NotImplementedError


if __name__ == "__main__":
    src = [3, 1, 3, 2, 1]
    assert dedupe_preserve_order(src) == [3, 1, 2]
    assert src == [3, 1, 3, 2, 1], "input was mutated"
    assert dedupe_preserve_order([]) == []

    d = {"timeout": 30, "retries": 3, "debug": True}
    o = {"timeout": 0, "retries": None, "region": "eu"}
    merged = merge_settings(d, o)
    assert merged == {"timeout": 0, "retries": 3, "debug": True, "region": "eu"}
    assert d == {"timeout": 30, "retries": 3, "debug": True}, "defaults mutated"
    assert merged is not d

    assert add_tag("a") == ["a"]
    assert add_tag("b") == ["b"], "state leaked between calls"
    mine = ["x"]
    assert add_tag("y", mine) is mine and mine == ["x", "y"]

    for falsy in ([], {}, "", 0, None, set(), 0.0):
        assert describe(falsy) == "empty", falsy
    for truthy in ("0", "False", [0], {"a": None}, -1):
        assert describe(truthy) == "has data", truthy

    print("ex_01: all checks passed ✅")
