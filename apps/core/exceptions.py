"""NotifyX errors and the DRF exception handler that turns every error into one envelope.

    {"error": {"code": ..., "message": ..., "details": {...}, "request_id": ...}}

See architecture.md §10 and rules.md §7.
"""

import logging
import math
from typing import Any

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404
from rest_framework import exceptions as drf_exceptions
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler
from rest_framework.views import set_rollback

logger = logging.getLogger(__name__)

INTERNAL_ERROR_CODE = "internal_error"
INTERNAL_ERROR_MESSAGE = "Something went wrong."

# DRF's own codes mapped to the public codes in architecture.md §10.
_DRF_CODE_MAP = {
    "invalid": "validation_error",
    "parse_error": "validation_error",
    "not_authenticated": "authentication_failed",
    "authentication_failed": "authentication_failed",
    "permission_denied": "forbidden",
    "not_found": "not_found",
    "throttled": "rate_limited",
}


class NotifyXError(Exception):
    """Base class: raise a subclass anywhere and the API answers with its code and status."""

    code = INTERNAL_ERROR_CODE
    message = INTERNAL_ERROR_MESSAGE
    http_status = 500

    def __init__(self, message: str | None = None, *, details: dict[str, Any] | None = None):
        self.message = message or type(self).message
        self.details = details or {}
        super().__init__(self.message)

    def response_headers(self) -> dict[str, str]:
        """Extra HTTP headers for the error response (none by default)."""
        return {}


class NotFound(NotifyXError):
    code = "not_found"
    message = "Not found."
    http_status = 404


class TemplateError(NotifyXError):
    code = "template_error"
    message = "The template could not be rendered."
    http_status = 400


class IdempotencyConflict(NotifyXError):
    """The Idempotency-Key was already used with a different request body (PRD FR-2.3)."""

    code = "idempotency_conflict"
    message = "This Idempotency-Key was already used with a different request body."
    http_status = 409


class RateLimited(NotifyXError):
    """A limit was reached; the client may try again after `retry_after` seconds."""

    code = "rate_limited"
    message = "Too many requests. Try again later."
    http_status = 429

    def __init__(self, message: str | None = None, *, retry_after: float):
        self.retry_after = max(1, math.ceil(retry_after))
        super().__init__(message, details={"retry_after": self.retry_after})

    def response_headers(self) -> dict[str, str]:
        return {"Retry-After": str(self.retry_after)}


class ServiceUnavailable(NotifyXError):
    """A dependency (database, Redis) is down on a synchronous path."""

    code = "service_unavailable"
    message = "Service temporarily unavailable."
    http_status = 503


class InvalidTransition(NotifyXError):
    """A status change the state machine forbids. A bug indicator: logged, answered as 500."""


class OTPError(NotifyXError):
    """A failed verification. The messages never say whether a challenge existed (FR-4.10)."""

    http_status = 400


class OTPInvalid(OTPError):
    code = "otp_invalid"
    message = "The code is incorrect."

    def __init__(self, *, attempts_remaining: int):
        self.attempts_remaining = attempts_remaining
        super().__init__(details={"attempts_remaining": attempts_remaining})


class OTPExpired(OTPError):
    """Expired, already used, superseded, another client's, or never existed: one answer."""

    code = "otp_expired"
    message = "The code is no longer valid. Request a new one."


class OTPAttemptsExceeded(OTPError):
    code = "otp_attempts_exceeded"
    message = "Too many wrong codes. Request a new one."


def error_envelope(code: str, message: str, details: Any, request_id: str | None) -> dict:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }


def exception_handler(exc: Exception, context: dict) -> Response:
    """DRF EXCEPTION_HANDLER: every error becomes the envelope; 5xx never leak internals."""
    request = context.get("request")
    request_id = getattr(request, "request_id", None)

    if isinstance(exc, NotifyXError):
        status, code, message, details = exc.http_status, exc.code, exc.message, exc.details
        headers = exc.response_headers()
    elif isinstance(exc, DjangoValidationError):
        # Services validate with Django's ValidationError (framework-independent).
        status, code, message, headers = 400, "validation_error", "Invalid input.", {}
        details = (
            exc.message_dict if hasattr(exc, "error_dict") else {"non_field_errors": exc.messages}
        )
    else:
        response = drf_exception_handler(exc, context)  # handles APIException and Http404
        if response is None:
            status, code, message, details, headers = 500, INTERNAL_ERROR_CODE, "", {}, {}
        else:
            status = response.status_code
            code, message, details = _describe_drf_error(exc)
            headers = {
                name: value
                for name, value in response.items()
                if name in ("WWW-Authenticate", "Retry-After", "Allow")
            }

    if status >= 500:
        is_ours = isinstance(exc, NotifyXError)
        logger.error(
            "server_error" if is_ours else "unhandled_exception",
            exc_info=exc,
            extra={"request_id": request_id},
        )
        details = {}  # never send internals to the client
        if not (is_ours and status != 500):
            # 500s get a generic message; a deliberate 503 keeps its public message.
            code, message = INTERNAL_ERROR_CODE, INTERNAL_ERROR_MESSAGE

    set_rollback()
    return Response(error_envelope(code, message, details, request_id), status, headers=headers)


def _describe_drf_error(exc: Exception) -> tuple[str, str, Any]:
    """Return (code, message, details) for an exception DRF already knows how to answer."""
    if isinstance(exc, Http404):
        return "not_found", "Not found.", {}

    if isinstance(exc, drf_exceptions.ValidationError):
        detail = exc.detail
        details = detail if isinstance(detail, dict) else {"non_field_errors": detail}
        return "validation_error", "Invalid input.", details

    default_code = getattr(exc, "default_code", "error")
    code = _DRF_CODE_MAP.get(default_code, default_code)
    detail = getattr(exc, "detail", "")
    return code, str(detail), {}
