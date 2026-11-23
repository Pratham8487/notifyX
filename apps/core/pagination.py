"""Cursor pagination for every list endpoint (architecture.md §10).

`?cursor=...&page_size=...`: newest first, 50 per page by default (REST_FRAMEWORK PAGE_SIZE),
at most 200. A cursor is a bookmark, so new rows don't shift pages and deep pages stay fast.
"""

from rest_framework.pagination import CursorPagination


class DefaultCursorPagination(CursorPagination):
    ordering = "-created_at"
    page_size_query_param = "page_size"
    max_page_size = 200
