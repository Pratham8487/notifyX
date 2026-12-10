"""DRF authentication: `Authorization: Api-Key <key>` (PRD FR-1.2, FR-1.3)."""

from rest_framework.authentication import BaseAuthentication, get_authorization_header
from rest_framework.exceptions import AuthenticationFailed

from apps.clients.services import get_client_for_key, touch_last_used
from apps.core.logging import bind_client

INVALID_KEY_MESSAGE = "Invalid API key."


class ApiKeyAuthentication(BaseAuthentication):
    """Authenticates a client application by its API key.

    - No Authorization header, or another scheme: returns None, so the request is anonymous
      and the default IsAuthenticated permission answers 401.
    - Api-Key with a malformed, unknown or inactive key: 401 with one generic message, so
      the response never reveals which case it was. The key is never echoed or logged.
    - Success: request.user and request.auth are both the APIClient.
    """

    keyword = "Api-Key"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword.lower().encode():
            return None
        if len(parts) != 2:
            raise AuthenticationFailed(INVALID_KEY_MESSAGE)
        try:
            raw_key = parts[1].decode("ascii")
        except UnicodeDecodeError:
            raise AuthenticationFailed(INVALID_KEY_MESSAGE) from None

        client = get_client_for_key(raw_key)
        if client is None:
            raise AuthenticationFailed(INVALID_KEY_MESSAGE)
        touch_last_used(client)
        bind_client(client.pk)  # log lines of this request name the client, never the key
        return (client, client)

    def authenticate_header(self, request):
        # Makes DRF answer 401 (with WWW-Authenticate: Api-Key) instead of 403.
        return self.keyword
