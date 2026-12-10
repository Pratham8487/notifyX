"""Notification API (PRD FR-2.1, 2.2, 2.4, 2.5).

POST creates, test-renders and queues: 202 with status QUEUED, and the API never calls the
provider. A Celery worker sends it later (services.deliver(), called directly here). GET detail
and list are scoped to the caller, never echo `context`, and the list filters by status, kind,
recipient and creation time.
"""

import datetime as dt
import json
import uuid

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.notifications.models import Notification
from apps.notifications.services import deliver
from apps.providers.base import PermanentProviderError
from tests.factories import EmailTemplateFactory, NotificationFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/notifications/"
MAX_CONTEXT_BYTES = 32 * 1024
DETAIL_FIELDS = {
    "id",
    "status",
    "kind",
    "priority",
    "recipient",
    "template",
    "template_version",
    "attempt_count",
    "last_error_code",
    "provider_message_id",
    "created_at",
    "queued_at",
    "processing_started_at",
    "sent_at",
    "failed_at",
}
BASE_TIME = dt.datetime(2026, 11, 26, 10, 0, tzinfo=dt.UTC)


def detail_url(notification_id) -> str:
    return f"{URL}{notification_id}/"


def error(response) -> dict:
    return response.json()["error"]


def post(client, payload, **changes):
    return client.post(URL, {**payload, **changes}, format="json")


@pytest.fixture
def post_and_send(auth_client, django_capture_on_commit_callbacks):
    """POST as the API does outside a test transaction (on_commit runs: the row is QUEUED and
    the task goes to the test broker), then send it the way the worker does."""

    def _post_and_send(payload):
        with django_capture_on_commit_callbacks(execute=True):
            created = post(auth_client, payload)
        deliver(created.json()["id"])
        return created

    return _post_and_send


@pytest.fixture
def plain_template(client_app):
    """A template without variables, so any context renders."""
    return EmailTemplateFactory(
        api_client=client_app, name="plain", subject="Hi", html_body="<p>Hi</p>", text_body="Hi"
    )


@pytest.fixture
def make(client_app, order_receipt_template):
    """Store a notification for client_app, created `minutes_ago` before BASE_TIME."""

    def _make(minutes_ago: int = 0, **fields) -> Notification:
        notification = NotificationFactory(
            api_client=client_app, template=order_receipt_template, **fields
        )
        Notification.objects.filter(pk=notification.pk).update(
            created_at=BASE_TIME - dt.timedelta(minutes=minutes_ago)
        )
        notification.refresh_from_db()
        return notification

    return _make


def listed_ids(response) -> list[str]:
    assert response.status_code == 200, response.content
    return [item["id"] for item in response.json()["results"]]


# --- POST: valid requests ----------------------------------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_create_queues_and_returns_202_without_sending(
    auth_client, order_receipt_template, notification_payload, fake_provider
):
    """Real commits, as in production: on_commit runs during the request."""
    response = post(auth_client, notification_payload)

    assert response.status_code == 202
    body = response.json()
    assert body.keys() == {"id", "status", "kind", "created_at"}
    assert (body["status"], body["kind"]) == ("QUEUED", "STANDARD")
    assert fake_provider.sends_for(body["id"]) == 0  # the API never calls the provider
    notification = Notification.objects.get(pk=body["id"])
    assert notification.template == order_receipt_template
    assert notification.priority == "NORMAL"
    assert notification.context == notification_payload["context"]


def test_create_requires_an_api_key(api_client, order_receipt_template, notification_payload):
    response = post(api_client, notification_payload)
    assert response.status_code == 401
    assert error(response)["code"] == "authentication_failed"
    assert not Notification.objects.exists()


def test_the_sent_email_is_the_rendered_template(
    post_and_send, order_receipt_template, notification_payload, fake_provider
):
    created = post_and_send(notification_payload).json()

    [message] = fake_provider.messages_for(created["id"])
    assert (message.to, message.subject) == ("user@example.com", "Your order ORD-1001")
    assert message.text == "Hi John, you paid 2500."


def test_a_failed_send_shows_on_get_with_the_reason(
    auth_client, post_and_send, order_receipt_template, notification_payload, fake_provider, mocker
):
    """The notification was accepted and stored; only the send failed."""
    error = PermanentProviderError(code="smtp_recipient_refused")
    mocker.patch.object(fake_provider, "send", autospec=True, side_effect=error)

    created = post_and_send(notification_payload)

    assert created.status_code == 202
    body = auth_client.get(detail_url(created.json()["id"])).json()
    assert (body["status"], body["last_error_code"]) == ("FAILED", "smtp_recipient_refused")
    assert body["failed_at"] is not None
    assert (body["sent_at"], body["provider_message_id"]) == (None, None)


def test_a_rejected_request_sends_nothing(
    auth_client, order_receipt_template, notification_payload, fake_provider, mocker
):
    send = mocker.spy(fake_provider, "send")

    response = post(auth_client, notification_payload, recipient="not-an-email")

    assert response.status_code == 400
    send.assert_not_called()


@pytest.mark.parametrize(
    ("given", "stored"), [("high", "HIGH"), ("LOW", "LOW"), ("Normal", "NORMAL")]
)
def test_priority_is_case_insensitive(
    auth_client, order_receipt_template, notification_payload, given, stored
):
    response = post(auth_client, notification_payload, priority=given)
    assert response.status_code == 202
    assert Notification.objects.get(pk=response.json()["id"]).priority == stored


def test_priority_and_context_are_optional(auth_client, plain_template):
    response = auth_client.post(
        URL, {"recipient": "user@example.com", "template": "plain"}, format="json"
    )
    assert response.status_code == 202
    notification = Notification.objects.get(pk=response.json()["id"])
    assert (notification.priority, notification.context) == ("NORMAL", {})


def test_the_recipient_is_normalized(auth_client, order_receipt_template, notification_payload):
    response = post(auth_client, notification_payload, recipient="  John@Example.COM ")
    assert response.status_code == 202
    assert Notification.objects.get(pk=response.json()["id"]).recipient == "John@example.com"


def test_context_up_to_32_kb_is_accepted(auth_client, plain_template, notification_payload):
    context = {"b": "x" * (MAX_CONTEXT_BYTES - len('{"b":""}'))}
    assert len(json.dumps(context, separators=(",", ":"))) == MAX_CONTEXT_BYTES

    response = post(auth_client, notification_payload, template="plain", context=context)

    assert response.status_code == 202


# --- POST: invalid requests --------------------------------------------------------------------


def test_missing_fields_are_named(auth_client):
    response = auth_client.post(URL, {}, format="json")
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert {"recipient", "template"} <= error(response)["details"].keys()


@pytest.mark.parametrize(
    "recipient",
    [
        "not-an-email",
        "user@example.com\r\nBcc: victim@example.com",
        "a" * 250 + "@x.com",
        "two words@example.com",
        "",
        12345,
    ],
)
def test_an_invalid_email_is_rejected(
    auth_client, order_receipt_template, notification_payload, recipient
):
    response = post(auth_client, notification_payload, recipient=recipient)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert "recipient" in error(response)["details"]


@pytest.mark.parametrize("priority", ["urgent", "", None, 5])
def test_an_invalid_priority_is_rejected(
    auth_client, order_receipt_template, notification_payload, priority
):
    response = post(auth_client, notification_payload, priority=priority)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert "priority" in error(response)["details"]


@pytest.mark.parametrize("context", [["a", "list"], "text", 5, True, None])
def test_context_must_be_a_json_object(
    auth_client, order_receipt_template, notification_payload, context
):
    response = post(auth_client, notification_payload, context=context)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert "context" in error(response)["details"]


@pytest.mark.parametrize(
    "context",
    [
        {"b": "x" * (MAX_CONTEXT_BYTES - len('{"b":""}') + 1)},  # one byte over
        {"b": "é" * 16381},  # fewer characters than the limit, but more UTF-8 bytes
    ],
    ids=["one-byte-over", "multibyte"],
)
def test_context_over_32_kb_is_rejected(auth_client, plain_template, notification_payload, context):
    response = post(auth_client, notification_payload, template="plain", context=context)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert error(response)["details"]["context"] == ["Must be at most 32 KB of JSON."]


@pytest.mark.parametrize(
    "context",
    [{"name": "a\u0000b"}, {"a\u0000": 1}, {"items": [{"deep": ["\u0000"]}]}],
    ids=["value", "key", "nested"],
)
def test_context_with_a_nul_character_is_a_400_not_a_500(
    auth_client, plain_template, notification_payload, context
):
    """PostgreSQL's JSONB cannot store \\u0000; without this check the INSERT fails with 500."""
    response = post(auth_client, notification_payload, template="plain", context=context)
    assert response.status_code == 400
    assert "context" in error(response)["details"]


@pytest.mark.parametrize("template", ["Bad Name!", "", None])
def test_an_invalid_template_name_is_a_validation_error(
    auth_client, notification_payload, template
):
    response = post(auth_client, notification_payload, template=template)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert "template" in error(response)["details"]


def test_an_unknown_template_is_a_template_error(auth_client, notification_payload):
    response = post(auth_client, notification_payload, template="nope")
    assert response.status_code == 400
    assert error(response)["code"] == "template_error"
    assert error(response)["details"] == {"template": ["Unknown template: nope"]}


def test_an_undefined_variable_is_a_template_error(
    auth_client, order_receipt_template, notification_payload
):
    """Acceptance criterion 3 at the API: nothing is stored."""
    response = post(
        auth_client, notification_payload, context={"customer_name": "John", "amount": 1}
    )

    assert response.status_code == 400
    assert error(response) == {
        "code": "template_error",
        "message": "Template variable 'order_id' is undefined.",
        "details": {"context": ["Missing variable: order_id"]},
        "request_id": response["X-Request-ID"],
    }
    assert not Notification.objects.exists()


# --- GET detail --------------------------------------------------------------------------------


def test_detail_returns_the_contract_fields(
    auth_client, post_and_send, order_receipt_template, notification_payload, fake_provider
):
    created = post_and_send(notification_payload).json()

    response = auth_client.get(detail_url(created["id"]))

    assert response.status_code == 200
    body = response.json()
    # The detail adds the send attempts to the list item's fields (Phase 5).
    assert body.keys() == DETAIL_FIELDS | {"attempts"}
    (attempt,) = body["attempts"]
    assert attempt.keys() == {
        "attempt_number",
        "provider",
        "outcome",
        "error_code",
        "duration_ms",
        "started_at",
        "finished_at",
    }
    assert (attempt["attempt_number"], attempt["provider"]) == (1, "fake")
    assert (attempt["outcome"], attempt["error_code"]) == ("SUCCESS", None)
    assert body["id"] == created["id"]
    assert (body["status"], body["kind"], body["priority"]) == ("SENT", "STANDARD", "NORMAL")
    assert (body["template"], body["template_version"]) == ("order_receipt", 1)
    assert body["recipient"] == "user@example.com"
    assert body["created_at"] == created["created_at"]
    assert body["attempt_count"] == 1
    assert body["last_error_code"] is None
    assert body["provider_message_id"].startswith("fake-")
    for lifecycle in ("queued_at", "processing_started_at", "sent_at"):
        assert body[lifecycle] is not None
    assert body["failed_at"] is None


def test_detail_shows_lifecycle_values(auth_client, make):
    notification = make(
        status="FAILED",
        attempt_count=3,
        last_error_code="MessageRejected",
        provider_message_id="m-1",
    )
    Notification.objects.filter(pk=notification.pk).update(failed_at=BASE_TIME)

    body = auth_client.get(detail_url(notification.id)).json()

    assert (body["status"], body["attempt_count"]) == ("FAILED", 3)
    assert (body["last_error_code"], body["provider_message_id"]) == ("MessageRejected", "m-1")
    assert dt.datetime.fromisoformat(body["failed_at"]) == BASE_TIME


def test_timestamps_are_ist(auth_client, make):
    """Architecture §10: ISO-8601 in IST, always with the +05:30 offset."""
    notification = make()  # created at BASE_TIME, 10:00 UTC
    Notification.objects.filter(pk=notification.pk).update(sent_at=BASE_TIME)

    body = auth_client.get(detail_url(notification.id)).json()

    assert body["created_at"] == "2026-11-26T15:30:00+05:30"
    assert body["sent_at"] == "2026-11-26T15:30:00+05:30"


def test_detail_never_echoes_the_context(auth_client, order_receipt_template, notification_payload):
    created = post(auth_client, notification_payload).json()
    response = auth_client.get(detail_url(created["id"]))
    assert "context" not in response.json()
    assert "ORD-1001" not in response.content.decode()


def test_an_old_notification_keeps_its_template_version(
    auth_client, order_receipt_template, notification_payload
):
    created = post(auth_client, notification_payload).json()
    auth_client.put(
        "/api/v1/templates/order_receipt/", {"subject": "v2", "text_body": "v2"}, format="json"
    )

    old = auth_client.get(detail_url(created["id"])).json()
    new = post(auth_client, notification_payload).json()

    assert old["template_version"] == 1
    assert auth_client.get(detail_url(new["id"])).json()["template_version"] == 2


@pytest.mark.parametrize("notification_id", [uuid.uuid4(), "not-a-uuid"])
def test_detail_of_an_unknown_id_is_404(auth_client, notification_id):
    response = auth_client.get(detail_url(notification_id))
    assert response.status_code == 404
    assert error(response)["code"] == "not_found"


def test_detail_requires_an_api_key(api_client, make):
    response = api_client.get(detail_url(make().id))
    assert response.status_code == 401


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_notifications_cannot_be_changed_or_deleted(auth_client, make, method):
    notification = make()
    response = getattr(auth_client, method)(detail_url(notification.id), {}, format="json")
    assert response.status_code == 405
    assert error(response)["code"] == "method_not_allowed"


# --- GET list: order, pagination, shape --------------------------------------------------------


def test_list_is_newest_first(auth_client, make):
    old, new, middle = make(minutes_ago=30), make(minutes_ago=0), make(minutes_ago=10)
    assert listed_ids(auth_client.get(URL)) == [str(new.id), str(middle.id), str(old.id)]


def test_list_is_cursor_paginated(auth_client, make):
    rows = [make(minutes_ago=n) for n in range(3)]

    first = auth_client.get(URL, {"page_size": 2}).json()
    second = auth_client.get(first["next"]).json()

    assert [item["id"] for item in first["results"]] == [str(r.id) for r in rows[:2]]
    assert [item["id"] for item in second["results"]] == [str(rows[2].id)]
    assert second["next"] is None
    assert "cursor=" in first["next"]


def test_list_items_use_the_detail_shape_without_context(auth_client, make):
    make()
    item = auth_client.get(URL).json()["results"][0]
    assert item.keys() == DETAIL_FIELDS


def test_list_requires_an_api_key(api_client):
    assert api_client.get(URL).status_code == 401


def test_list_query_count_does_not_grow_with_rows(auth_client, make):
    """select_related: no extra query per row for the template name and version."""
    make()
    with CaptureQueriesContext(connection) as one_row:
        auth_client.get(URL)
    for n in range(1, 6):
        make(minutes_ago=n)
    with CaptureQueriesContext(connection) as six_rows:
        auth_client.get(URL)

    assert len(six_rows) == len(one_row)


# --- GET list: filters -------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["SENT", "sent"])
def test_filter_by_status(auth_client, make, value):
    sent = make(status="SENT")
    make(status="PENDING", minutes_ago=1)
    assert listed_ids(auth_client.get(URL, {"status": value})) == [str(sent.id)]


@pytest.mark.parametrize("value", ["OTP", "otp"])
def test_filter_by_kind(auth_client, make, value):
    otp = make(kind="OTP")
    make(kind="STANDARD", minutes_ago=1)
    assert listed_ids(auth_client.get(URL, {"kind": value})) == [str(otp.id)]


def test_filter_by_recipient_normalizes_the_domain_only(auth_client, make):
    asha = make(recipient="Asha@example.com")
    make(recipient="someone@example.com", minutes_ago=1)

    assert listed_ids(auth_client.get(URL, {"recipient": "Asha@EXAMPLE.com"})) == [str(asha.id)]
    assert listed_ids(auth_client.get(URL, {"recipient": "asha@example.com"})) == []


def test_filter_by_creation_time_range(auth_client, make):
    old, middle, new = make(minutes_ago=30), make(minutes_ago=10), make(minutes_ago=0)
    after = (BASE_TIME - dt.timedelta(minutes=20)).isoformat()
    before = (BASE_TIME - dt.timedelta(minutes=5)).isoformat()

    assert listed_ids(auth_client.get(URL, {"created_after": after})) == [
        str(new.id),
        str(middle.id),
    ]
    assert listed_ids(auth_client.get(URL, {"created_before": before})) == [
        str(middle.id),
        str(old.id),
    ]
    both = auth_client.get(URL, {"created_after": after, "created_before": before})
    assert listed_ids(both) == [str(middle.id)]


def test_created_after_is_inclusive_and_created_before_exclusive(auth_client, make):
    row = make()
    at = BASE_TIME.isoformat()
    assert listed_ids(auth_client.get(URL, {"created_after": at})) == [str(row.id)]
    assert listed_ids(auth_client.get(URL, {"created_before": at})) == []


def test_a_time_without_an_offset_is_read_as_ist(auth_client, make):
    """API times are IST (architecture.md §10): 15:20 means 15:20+05:30, i.e. 09:50 UTC."""
    make(minutes_ago=30)  # 09:30 UTC = 15:00 IST
    recent = make(minutes_ago=10)  # 09:50 UTC = 15:20 IST

    response = auth_client.get(URL, {"created_after": "2026-11-26T15:20:00"})

    assert listed_ids(response) == [str(recent.id)]


def test_a_time_with_an_offset_is_respected(auth_client, make):
    make(minutes_ago=30)
    recent = make(minutes_ago=10)

    response = auth_client.get(URL, {"created_after": "2026-11-26T09:50:00Z"})

    assert listed_ids(response) == [str(recent.id)]


def test_filters_combine(auth_client, make):
    match = make(status="SENT", recipient="a@example.com")
    make(status="SENT", recipient="b@example.com", minutes_ago=1)
    make(status="PENDING", recipient="a@example.com", minutes_ago=2)

    response = auth_client.get(URL, {"status": "SENT", "recipient": "a@example.com"})

    assert listed_ids(response) == [str(match.id)]


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"status": "DONE"}, "status"),
        ({"kind": "SMS"}, "kind"),
        ({"recipient": "not-an-email"}, "recipient"),
        ({"created_after": "yesterday"}, "created_after"),
        ({"created_before": "2026-13-45T00:00:00Z"}, "created_before"),
    ],
)
def test_an_invalid_filter_value_is_a_validation_error(auth_client, params, field):
    response = auth_client.get(URL, params)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert field in error(response)["details"]


def test_unknown_query_parameters_are_ignored(auth_client, make):
    row = make()
    assert listed_ids(auth_client.get(URL, {"colour": "blue"})) == [str(row.id)]
