"""Step 2.6 · ORM practice. You write these.

Run:   uv run pytest exercises -v            (from backend/)
One:   uv run pytest exercises -k open_incidents

Rules
- Replace each `raise NotImplementedError`. Don't edit test_orm_queries.py.
- No Python-side filtering/sorting/counting (no `for` loops building results
  from .all(), no sorted(), no len(list(...))). The DATABASE does the work.
- Every function that takes `org` must only ever return that org's data.
- Debug a query:  print(qs.query)   or   print(qs.explain())

Cheat sheet (SQL / Mongoose → Django)
  WHERE a = 1 AND b = 2         .filter(a=1, b=2)
  WHERE a IN (...)              .filter(a__in=[...])
  WHERE NOT ...                 .exclude(...)       or  ~Q(...)
  ... OR ...                    Q(...) | Q(...)
  JOIN + WHERE on other table   .filter(service__slug="db")   ← double underscore
  ILIKE '%x%'                   .filter(title__icontains="x")
  IS NULL                       .filter(assignee__isnull=True)
  compare two columns           .filter(resolved_at__gt=F("triggered_at"))
  ORDER BY x DESC               .order_by("-x")
  GROUP BY + COUNT              .values("status").annotate(n=Count("id"))
  computed column per row       .annotate(open_count=Count(...))
  one value for whole set       .aggregate(avg=Avg(...))   → returns a dict
  JOIN to load FK objects       .select_related("service", "assignee")   (FK / one-to-one)
  load reverse/M2M in 1 query   .prefetch_related("incidents")   (2nd query, joined in Python)

QuerySets are LAZY: building one runs no SQL. SQL runs when you iterate,
slice, call list()/len()/bool(), .count(), .exists(), .get(), .first()...
Prefer returning QuerySets: the caller can keep chaining (.filter, [:10]).
"""

# ruff: noqa: F401  (imports you will need; remove this line when done)
from apps.accounts.models import User
from apps.incidents.models import Incident
from apps.organizations.models import Organization


# ── Part A · filtering ─────────────────────────────────────────────────────
def open_incidents(org: Organization):
    """Not resolved (triggered or acknowledged), newest triggered_at first."""
    raise NotImplementedError


def incidents_for_service_slug(org: Organization, slug: str):
    """Incidents on the org's service with this slug, newest first.
    One query, filtering across the relation (no separate Service lookup)."""
    raise NotImplementedError


def orgs_owned_by(user: User):
    """Organizations where `user` has the OWNER role, ordered by name.
    Start from Organization.objects and filter across memberships."""
    raise NotImplementedError


# ── Part B · Q and F ───────────────────────────────────────────────────────
def unassigned_critical(org: Organization):
    """Open incidents with severity SEV1 or SEV2 and no assignee, newest first.
    Use Q objects for the OR."""
    raise NotImplementedError


def search_incidents(org: Organization, text: str):
    """Case-insensitive match of `text` in title OR description OR the
    service's name. Newest first."""
    raise NotImplementedError


def slow_acknowledgements(org: Organization, minutes: int):
    """Incidents acknowledged MORE than `minutes` after they triggered.
    Compare two columns with F(); `F("x") + timedelta(...)` is valid SQL.
    Newest first."""
    raise NotImplementedError


# ── Part C · aggregation ───────────────────────────────────────────────────
def incident_counts_by_status(org: Organization) -> dict[str, int]:
    """{"triggered": 2, "acknowledged": 1, "resolved": 2}
    One GROUP BY query. Statuses with no incidents may be left out.
    Then try this: add .order_by("-triggered_at") before .values(...), and
    read print(qs.query). Why do the counts break? (Meta.ordering is ignored
    for GROUP BY since Django 3.1, but an explicit order_by() is not.)"""
    raise NotImplementedError


def services_with_open_counts(org: Organization):
    """The org's services, each annotated with `open_count` (number of open
    incidents). Services with zero must be included (with 0).
    Order: open_count descending, then name.
    Hint: Count("incidents", filter=Q(...))."""
    raise NotImplementedError


def mean_time_to_resolve(org: Organization):
    """Average (resolved_at - triggered_at) over the org's resolved incidents,
    as a timedelta. None if nothing is resolved. One query: .aggregate()."""
    raise NotImplementedError


# ── Part D · N+1 ───────────────────────────────────────────────────────────
def incident_feed(org: Organization) -> list[dict]:
    """[{"number": 1, "title": "...", "service": "<service name>",
         "assignee": "<email or None>"}, ...]  newest first.
    The test allows exactly ONE query. Write the naive version first, run
    the test, read the failure (it lists every query), then fix it."""
    raise NotImplementedError


def services_with_open_incidents(org: Organization):
    """The org's services ordered by name, each with an attribute
    `open_incidents`: a list of its open incidents, newest first.
    Iterating everything must cost exactly TWO queries.
    Hint: Prefetch("incidents", queryset=..., to_attr="open_incidents")."""
    raise NotImplementedError
