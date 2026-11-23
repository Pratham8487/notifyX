"""Django-level error views, so errors outside DRF views (an unknown URL, a crash in
middleware) also use the error envelope. Health checks are added here in Phase 6.

Django uses handler404/handler500 only when DEBUG is False.
"""

from django.http import JsonResponse

from apps.core.exceptions import INTERNAL_ERROR_CODE, INTERNAL_ERROR_MESSAGE, error_envelope


def not_found(request, exception=None):
    body = error_envelope("not_found", "Not found.", {}, getattr(request, "request_id", None))
    return JsonResponse(body, status=404)


def server_error(request):
    body = error_envelope(
        INTERNAL_ERROR_CODE, INTERNAL_ERROR_MESSAGE, {}, getattr(request, "request_id", None)
    )
    return JsonResponse(body, status=500)
