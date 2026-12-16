"""Lesson 1 · Exercise 2 — *args, **kwargs, keyword-only args, f-strings.

Run:  uv run python learning/lesson01/ex_02_functions.py

Why this matters for Django: you'll see `def save(self, *args, **kwargs)`,
`Model.objects.filter(**filters)` and `super().__init__(*args, **kwargs)`
constantly. This exercise builds the muscle memory.
"""


def log_line(level, *parts, sep=" ", **context) -> str:
    """Build a structured log line.

    log_line("error", "db", "down")                    -> "[ERROR] db down"
    log_line("info", "deploy", "ok", service="api", region="eu")
        -> "[INFO] deploy ok | region=eu service=api"     (context keys SORTED)
    log_line("warn", "a", "b", sep="/")                -> "[WARN] a/b"

    Use an f-string. `sep` is keyword-only because it comes after *parts.
    """
    body = sep.join(parts)
    context_str = " ".join(f"{k}={v}" for k, v in sorted(context.items()))
    if context_str:
        return f"[{level.upper()}] {body} | {context_str}"
    return f"[{level.upper()}] {body}"


def create_incident(title, *, severity="sev3", assignee=None) -> dict:
    """Return a dict representing an incident.

    create_incident("db down", severity="sev1", assignee="bob")
        -> {"title": "db down", "severity": "sev1", "assignee": "bob"}

    `severity` and `assignee` are keyword-only args.
    """
    return {"title": title, "severity": severity, "assignee": assignee}


def apply_filters(rows: list[dict], **filters) -> list[dict]:
    """Return rows where every key=value in `filters` matches exactly.

    apply_filters(rows, status="open", severity="sev1")
    A mini version of Django's `Incident.objects.filter(status="open", ...)`.
    With no filters, return all rows (as a new list).
    """
    return [row for row in rows if all(row.get(k) == v for k, v in filters.items())]


if __name__ == "__main__":
    assert log_line("error", "db", "down") == "[ERROR] db down"
    assert (
        log_line("info", "deploy", "ok", service="api", region="eu")
        == "[INFO] deploy ok | region=eu service=api"
    )
    assert log_line("warn", "a", "b", sep="/") == "[WARN] a/b"

    try:
        create_incident("x", "sev1")  # positional severity must fail
    except TypeError:
        pass
    else:
        raise AssertionError("severity should be keyword-only")

    opts = {"severity": "sev1", "assignee": "bob"}
    assert create_incident("db down", **opts)["assignee"] == "bob"  # dict spread

    rows = [
        {"id": 1, "status": "open", "severity": "sev1"},
        {"id": 2, "status": "resolved", "severity": "sev1"},
        {"id": 3, "status": "open", "severity": "sev2"},
    ]
    assert [r["id"] for r in apply_filters(rows, status="open")] == [1, 3]
    assert [r["id"] for r in apply_filters(rows, status="open", severity="sev1")] == [1]
    everything = apply_filters(rows)
    assert everything == rows and everything is not rows

    print("ex_02: all checks passed ✅")
