"""Every JSON endpoint answers too-deeply nested JSON with 400, never 500.

Without the limit, a body nested about 16,000 levels parses but makes json.dumps raise
RecursionError later, and about 20,000 levels breaks the parser itself: both were 500s.
"""

import pytest

from apps.notifications.models import Notification
from tests.factories import EmailTemplateFactory

pytestmark = pytest.mark.django_db

ENDPOINTS = ["/api/v1/notifications/", "/api/v1/templates/"]


def nested_lists(depth: int) -> str:
    return "[" * depth + "]" * depth


def post_raw(client, url: str, body: str):
    return client.generic("POST", url, body, content_type="application/json")


@pytest.mark.parametrize("url", ENDPOINTS)
@pytest.mark.parametrize("depth", [33, 16_000, 100_000])
def test_too_deep_json_is_a_400(auth_client, url, depth):
    body = '{"x":' + nested_lists(depth - 1) + "}"  # `depth` levels in total

    response = post_raw(auth_client, url, body)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == "JSON is nested deeper than 32 levels."


def test_a_context_within_the_limit_is_accepted(auth_client, client_app):
    EmailTemplateFactory(
        api_client=client_app, name="plain", subject="Hi", html_body="<p>Hi</p>", text_body="Hi"
    )
    # body object (1) + context object (2) + 30 lists = 32 levels
    body = (
        '{"recipient": "user@example.com", "template": "plain", "context": {"x": '
        + nested_lists(30)
        + "}}"
    )

    response = post_raw(auth_client, ENDPOINTS[0], body)

    assert response.status_code == 202
    assert Notification.objects.count() == 1
