from rest_framework import pagination


class CursorPagination(pagination.CursorPagination):
    """Default pagination for every list endpoint.

    Response: {"next": url | null, "previous": url | null, "results": [...]}

    Why cursor, not ?page=3: an offset page shifts when rows are inserted
    above it (new incidents arrive constantly), so clients see duplicates or
    miss rows. A cursor encodes "after this position", so it doesn't shift, and
    the SQL is `WHERE (sort key) > position LIMIT n`, which an index serves
    without counting or skipping rows. The tradeoff: no total count and no
    jumping to page N, which an incident feed doesn't need.

    Ordering comes from the view's OrderingFilter (the view's `ordering`, or
    ?ordering=), else from `ordering` below. Its first field is the position.
    For ties in the first field DRF adds an offset, so the ordering should end
    in a unique field (e.g. "id") to make the order deterministic.
    """

    page_size = 50
    page_size_query_param = "page_size"
    max_page_size = 100
    ordering = "-created_at"
