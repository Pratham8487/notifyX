"""RequestIDMiddleware: accept a safe X-Request-ID or generate one; echo it back."""

import uuid

import pytest
from django.http import HttpResponse
from django.test import RequestFactory

from apps.core.middleware import REQUEST_ID_HEADER, RequestIDMiddleware


def run_middleware(headers: dict | None = None):
    seen = {}

    def view(request):
        seen["request_id"] = request.request_id
        return HttpResponse("ok")

    request = RequestFactory().get("/", headers=headers or {})
    response = RequestIDMiddleware(view)(request)
    return seen["request_id"], response


def test_generates_a_uuid_when_the_header_is_missing():
    request_id, response = run_middleware()
    uuid.UUID(request_id)  # raises if not a UUID
    assert response[REQUEST_ID_HEADER] == request_id


def test_each_request_gets_its_own_id():
    first, _ = run_middleware()
    second, _ = run_middleware()
    assert first != second


@pytest.mark.parametrize("client_id", ["order-1001_retry-2", "a" * 64, "ABC123"])
def test_accepts_a_safe_client_supplied_id(client_id):
    request_id, response = run_middleware({REQUEST_ID_HEADER: client_id})
    assert request_id == client_id
    assert response[REQUEST_ID_HEADER] == client_id


@pytest.mark.parametrize(
    "client_id",
    ["", "a" * 65, "has space", "semi;colon", "<script>", "line\nbreak", "ünïcode"],
)
def test_replaces_an_unsafe_client_supplied_id(client_id):
    request_id, response = run_middleware({REQUEST_ID_HEADER: client_id})
    assert request_id != client_id
    uuid.UUID(request_id)
    assert response[REQUEST_ID_HEADER] == request_id


def test_is_the_first_middleware(settings):
    assert settings.MIDDLEWARE[0] == "apps.core.middleware.RequestIDMiddleware"
