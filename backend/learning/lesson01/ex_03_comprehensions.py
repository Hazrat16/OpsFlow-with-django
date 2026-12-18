"""Lesson 1 · Exercise 3 — comprehensions, unpacking, sorting, dict building.

Run:  uv run python learning/lesson01/ex_03_comprehensions.py
Constraint: solve open_titles_by_severity / index_by_id / count_by_status
with comprehensions or builtins — no manual `for` + `.append()`.
"""

INCIDENTS = [
    {"id": 101, "title": "API 5xx spike", "status": "open", "severity": 2},
    {"id": 102, "title": "DB failover", "status": "resolved", "severity": 1},
    {"id": 103, "title": "Login latency", "status": "acknowledged", "severity": 3},
    {"id": 104, "title": "Payments down", "status": "open", "severity": 1},
]


def open_titles_by_severity(incidents: list[dict]) -> list[str]:
    """Titles of incidents that are NOT resolved, most severe first
    (severity 1 = worst). Ties: keep original order (Python's sort is stable).
    Hint: sorted(..., key=lambda i: ...)
    """
    open_incidents = [i for i in incidents if i["status"] != "resolved"]
    sorted_incidents = sorted(open_incidents, key=lambda i: i["severity"])
    return [i["title"] for i in sorted_incidents]


def index_by_id(incidents: list[dict]) -> dict[int, dict]:
    """{101: {...}, 102: {...}, ...} — like _.keyBy(incidents, "id")."""
    return {i["id"]: i for i in incidents}


def count_by_status(incidents: list[dict]) -> dict[str, int]:
    """{"open": 2, "resolved": 1, "acknowledged": 1}
    Bonus: find the stdlib class built for exactly this (module `collections`).
    """
    from collections import Counter

    return dict(Counter(i["status"] for i in incidents))


def parse_escalation(path: str) -> tuple[str, list[str]]:
    """ "alice>bob>carol" -> ("alice", ["bob", "carol"])
    "alice"             -> ("alice", [])
    Use star-unpacking:  first, *rest = ...   (≈ const [first, ...rest] = ...)
    """
    parts = path.split(">")
    first, *rest = parts
    return first, rest


if __name__ == "__main__":
    assert open_titles_by_severity(INCIDENTS) == [
        "Payments down",
        "API 5xx spike",
        "Login latency",
    ]
    idx = index_by_id(INCIDENTS)
    assert idx[103]["title"] == "Login latency" and len(idx) == 4
    assert dict(count_by_status(INCIDENTS)) == {
        "open": 2,
        "resolved": 1,
        "acknowledged": 1,
    }
    assert parse_escalation("alice>bob>carol") == ("alice", ["bob", "carol"])
    assert parse_escalation("alice") == ("alice", [])

    print("ex_03: all checks passed ✅")
