from django.db import IntegrityError


def constraint_name(exc: IntegrityError) -> str | None:
    """The Postgres constraint an IntegrityError violated, or None.

    Django wraps the driver's exception; psycopg's original (exc.__cause__)
    carries Postgres's structured error fields in `.diag`. Matching on the
    name is exact, unlike searching the error message text.
    """
    diag = getattr(exc.__cause__, "diag", None)
    return getattr(diag, "constraint_name", None)
