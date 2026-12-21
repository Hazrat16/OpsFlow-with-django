from django.utils.text import slugify


def slug_from_name(name: str, max_length: int) -> str:
    """ "Payments API (EU)" → "payments-api-eu", cut to fit the column.

    Returns "" when the name has nothing slug-able ("!!!"): the caller
    decides what error that is.
    """
    return slugify(name)[:max_length].strip("-")
