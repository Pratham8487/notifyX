"""DefaultCursorPagination: newest first, 50 per page by default, at most 200."""

from datetime import UTC, datetime, timedelta

import pytest
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.core.pagination import DefaultCursorPagination
from tests.testapp.models import Record


def drf_request(params: dict | None = None) -> Request:
    return Request(APIRequestFactory().get("/records/", params or {}))


def test_is_the_default_pagination_class(settings):
    assert (
        settings.REST_FRAMEWORK["DEFAULT_PAGINATION_CLASS"]
        == "apps.core.pagination.DefaultCursorPagination"
    )


@pytest.mark.parametrize(
    ("params", "expected"),
    [({}, 50), ({"page_size": "10"}, 10), ({"page_size": "500"}, 200)],
)
def test_page_size_defaults_to_50_and_is_capped_at_200(params, expected):
    assert DefaultCursorPagination().get_page_size(drf_request(params)) == expected


@pytest.mark.django_db
def test_pages_newest_first_with_a_next_cursor():
    base = datetime(2026, 11, 20, 10, 0, tzinfo=UTC)
    for minutes, name in [(0, "oldest"), (1, "middle"), (2, "newest")]:
        record = Record.objects.create(api_client="a", name=name)
        Record.objects.filter(pk=record.pk).update(created_at=base + timedelta(minutes=minutes))

    paginator = DefaultCursorPagination()
    page = paginator.paginate_queryset(
        Record.objects.all(), drf_request({"page_size": "2"}), view=None
    )

    assert [record.name for record in page] == ["newest", "middle"]
    assert paginator.get_next_link() is not None
    assert paginator.get_previous_link() is None
