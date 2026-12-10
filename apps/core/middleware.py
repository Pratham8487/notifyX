"""Request-ID middleware: every request gets an ID, echoed in the X-Request-ID response header.

The ID appears in error responses (error.request_id) and in every line logged while the
request runs (apps/core/logging.py), so a client's report can be matched to the logs.
"""

import re
import uuid

from apps.core.logging import bind_request, clear_context

REQUEST_ID_HEADER = "X-Request-ID"

# A client-supplied ID is kept only if it is short and harmless: letters, digits, "-" and "_",
# 1-64 characters. Anything else (spaces, newlines, markup) could corrupt logs, so it is replaced.
_SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get(REQUEST_ID_HEADER, "")
        if _SAFE_REQUEST_ID.fullmatch(incoming):
            request.request_id = incoming
        else:
            request.request_id = str(uuid.uuid4())

        bind_request(request.request_id)
        try:
            response = self.get_response(request)
        finally:
            clear_context()  # the thread serves other requests later
        response[REQUEST_ID_HEADER] = request.request_id
        return response
