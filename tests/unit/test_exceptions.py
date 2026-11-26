"""The error envelope: NotifyXError classes, the DRF exception handler and Django 404/500."""

import json
import logging

import pytest
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions as drf
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from apps.core.exceptions import (
    InvalidTransition,
    NotFound,
    NotifyXError,
    ServiceUnavailable,
    TemplateError,
)
from apps.core.views import not_found, server_error


class _ApiKeyStyleAuth(BaseAuthentication):
    """Authenticates nobody, but declares a scheme so DRF answers 401, not 403."""

    def authenticate(self, request):
        return None

    def authenticate_header(self, request):
        return "Api-Key"


def call_view_raising(exc: Exception, request_id: str | None = "req-123"):
    class RaisingView(APIView):
        authentication_classes = [_ApiKeyStyleAuth]
        permission_classes = [AllowAny]

        def get(self, request):
            raise exc

    request = APIRequestFactory().get("/raise/")
    if request_id is not None:
        request.request_id = request_id
    response = RaisingView.as_view()(request)
    response.render()
    return response


def envelope(code: str, message: str, details=None, request_id="req-123") -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "request_id": request_id,
        }
    }


# --- NotifyXError subclasses -----------------------------------------------------------


@pytest.mark.parametrize(
    ("exc", "status", "body"),
    [
        (
            NotFound("Notification not found."),
            404,
            envelope("not_found", "Notification not found."),
        ),
        (
            TemplateError("Template variable 'x' is undefined.", details={"context": ["x"]}),
            400,
            envelope("template_error", "Template variable 'x' is undefined.", {"context": ["x"]}),
        ),
        (
            ServiceUnavailable(),
            503,
            envelope("service_unavailable", "Service temporarily unavailable."),
        ),
    ],
)
def test_notifyx_errors_become_the_envelope(exc, status, body):
    response = call_view_raising(exc)
    assert response.status_code == status
    assert response.data == body


def test_every_notifyx_error_is_a_notifyx_error():
    for cls in (NotFound, TemplateError, ServiceUnavailable, InvalidTransition):
        assert issubclass(cls, NotifyXError)


def test_server_side_errors_hide_their_message_and_details(caplog):
    exc = InvalidTransition("PENDING -> SENT for 6f1c", details={"secret": "x"})

    with caplog.at_level(logging.ERROR, logger="apps.core.exceptions"):
        response = call_view_raising(exc)

    assert response.status_code == 500
    assert response.data == envelope("internal_error", "Something went wrong.")
    assert "6f1c" not in response.content.decode()
    assert any(record.exc_info for record in caplog.records)


# --- DRF and Django exceptions -----------------------------------------------------------


def test_django_validation_errors_from_services_are_400_validation_error():
    response = call_view_raising(DjangoValidationError({"name": ["Already exists."]}))
    assert response.status_code == 400
    assert response.data == envelope(
        "validation_error", "Invalid input.", {"name": ["Already exists."]}
    )


def test_django_validation_errors_without_a_field_go_under_non_field_errors():
    response = call_view_raising(DjangoValidationError("Needs a body."))
    assert response.status_code == 400
    assert response.data["error"]["details"] == {"non_field_errors": ["Needs a body."]}


def test_field_validation_errors_go_into_details():
    response = call_view_raising(drf.ValidationError({"recipient": ["Enter a valid email."]}))
    assert response.status_code == 400
    assert response.data == envelope(
        "validation_error", "Invalid input.", {"recipient": ["Enter a valid email."]}
    )


def test_non_field_validation_errors_go_under_non_field_errors():
    response = call_view_raising(drf.ValidationError(["Something is wrong."]))
    assert response.status_code == 400
    assert response.data["error"]["details"] == {"non_field_errors": ["Something is wrong."]}


@pytest.mark.parametrize(
    "exc",
    [drf.AuthenticationFailed("Invalid API key."), drf.NotAuthenticated()],
)
def test_authentication_errors_are_401_authentication_failed(exc):
    response = call_view_raising(exc)
    assert response.status_code == 401
    assert response.data["error"]["code"] == "authentication_failed"
    assert response["WWW-Authenticate"] == "Api-Key"


def test_permission_denied_is_403_forbidden():
    response = call_view_raising(drf.PermissionDenied())
    assert response.status_code == 403
    assert response.data["error"]["code"] == "forbidden"


@pytest.mark.parametrize("exc", [Http404(), drf.NotFound()])
def test_not_found_is_404_not_found(exc):
    response = call_view_raising(exc)
    assert response.status_code == 404
    assert response.data["error"]["code"] == "not_found"


def test_throttled_is_429_rate_limited_with_retry_after():
    response = call_view_raising(drf.Throttled(wait=30))
    assert response.status_code == 429
    assert response.data["error"]["code"] == "rate_limited"
    assert response["Retry-After"] == "30"


def test_unexpected_exceptions_become_500_without_leaking(caplog):
    with caplog.at_level(logging.ERROR, logger="apps.core.exceptions"):
        response = call_view_raising(RuntimeError("password=hunter2 in SELECT ..."))

    assert response.status_code == 500
    assert response.data == envelope("internal_error", "Something went wrong.")
    assert "hunter2" not in response.content.decode()
    assert any(record.exc_info for record in caplog.records)


def test_request_id_is_null_without_the_middleware():
    response = call_view_raising(NotFound(), request_id=None)
    assert response.data["error"]["request_id"] is None


# --- Django-level 404 / 500 (outside DRF views) -------------------------------------------


def test_django_404_handler_returns_the_envelope(rf):
    request = rf.get("/no-such-url/")
    request.request_id = "req-404"
    response = not_found(request, Http404())
    assert response.status_code == 404
    assert json.loads(response.content) == envelope("not_found", "Not found.", request_id="req-404")


def test_django_500_handler_returns_the_envelope(rf):
    request = rf.get("/boom/")
    request.request_id = "req-500"
    response = server_error(request)
    assert response.status_code == 500
    assert json.loads(response.content) == envelope(
        "internal_error", "Something went wrong.", request_id="req-500"
    )


def test_django_error_handlers_are_wired_in_the_root_urlconf():
    from config import urls

    assert urls.handler404 == "apps.core.views.not_found"
    assert urls.handler500 == "apps.core.views.server_error"


def test_drf_uses_the_notifyx_exception_handler(settings):
    assert settings.REST_FRAMEWORK["EXCEPTION_HANDLER"] == "apps.core.exceptions.exception_handler"
