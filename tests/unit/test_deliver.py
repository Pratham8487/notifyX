"""services.deliver() and send_now(): render, send and record the result (phases.md task 1.7).

deliver() is the future Celery task body (Phase 2), so it takes an ID and must be safe to run
twice. In Phase 1 every failure is final: transient errors are retried only from Phase 4.
"""

import logging

import pytest
from django.db.models import F

from apps.email_templates.services import create_version
from apps.notifications.enums import Status
from apps.notifications.models import Notification
from apps.notifications.services import deliver, send_now
from apps.providers.base import PermanentProviderError, SendResult, TransientProviderError
from tests.factories import NotificationFactory

pytestmark = pytest.mark.django_db

CONTEXT = {"customer_name": "John", "order_id": "ORD-1001", "amount": 2500}
RECIPIENT = "john@example.com"


@pytest.fixture
def make(client_app, order_receipt_template):
    """A notification for client_app's order_receipt template, in the given status."""

    def _make(status=Status.QUEUED, **fields) -> Notification:
        fields = {"recipient": RECIPIENT, "context": CONTEXT, **fields}
        return NotificationFactory(
            api_client=client_app, template=order_receipt_template, status=status, **fields
        )

    return _make


def reloaded(notification) -> Notification:
    notification.refresh_from_db()
    return notification


# --- Success -----------------------------------------------------------------------------------


def test_sending_marks_the_row_sent(make, fake_provider):
    notification = make()

    deliver(notification.id)

    notification = reloaded(notification)
    assert notification.status == Status.SENT
    assert fake_provider.sends_for(notification.id) == 1
    assert notification.attempt_count == 1
    assert notification.last_error_code == ""
    assert notification.processing_started_at is not None
    assert notification.sent_at is not None
    assert notification.failed_at is None


def test_the_provider_message_id_is_stored(make, fake_provider, mocker):
    notification = make()
    mocker.patch.object(
        fake_provider,
        "send",
        autospec=True,
        return_value=SendResult(provider="fake", provider_message_id="fake-123"),
    )

    deliver(notification.id)

    assert reloaded(notification).provider_message_id == "fake-123"


def test_the_email_is_rendered_from_the_context(make, fake_provider):
    notification = make()

    deliver(notification.id)

    [message] = fake_provider.messages_for(notification.id)
    assert message.notification_id == str(notification.id)
    assert message.to == RECIPIENT
    assert message.subject == "Your order ORD-1001"
    assert message.text == "Hi John, you paid 2500."
    assert message.html == "<p>Hi John, you paid 2500.</p>"


def test_the_pinned_template_version_is_used(make, fake_provider, client_app):
    """A newer version never changes an existing notification (PRD FR-3.4)."""
    notification = make()
    create_version(client_app, name="order_receipt", subject="NEW {{ order_id }}", text_body="new")

    deliver(notification.id)

    [message] = fake_provider.messages_for(notification.id)
    assert message.subject == "Your order ORD-1001"


def test_the_client_from_email_is_the_sender(make, fake_provider, client_app):
    client_app.from_email = "orders@shop.example"
    client_app.save(update_fields=["from_email"])
    notification = make()

    deliver(notification.id)

    assert fake_provider.messages_for(notification.id)[0].from_email == "orders@shop.example"


def test_without_a_client_from_email_the_default_sender_is_used(make, fake_provider, settings):
    settings.DEFAULT_FROM_EMAIL = "no-reply@notifyx.example"
    notification = make()

    deliver(notification.id)

    assert fake_provider.messages_for(notification.id)[0].from_email == "no-reply@notifyx.example"


# --- Failures: every one ends FAILED with a safe code ------------------------------------------


@pytest.mark.parametrize(
    "error",
    [
        PermanentProviderError(code="smtp_recipient_refused"),
        # Phase 1 has no retries: a transient error is final too (Phase 4 retries it).
        TransientProviderError(code="smtp_timeout"),
    ],
)
def test_a_provider_error_marks_the_row_failed(make, fake_provider, mocker, error):
    notification = make()
    mocker.patch.object(fake_provider, "send", autospec=True, side_effect=error)

    deliver(notification.id)

    notification = reloaded(notification)
    assert notification.status == Status.FAILED
    assert notification.last_error_code == error.code
    assert notification.attempt_count == 1
    assert notification.failed_at is not None
    assert (notification.sent_at, notification.provider_message_id) == (None, None)


def test_a_provider_error_is_logged_with_its_code(make, fake_provider, mocker, caplog):
    notification = make()
    error = PermanentProviderError(code="smtp_recipient_refused")
    mocker.patch.object(fake_provider, "send", autospec=True, side_effect=error)

    deliver(notification.id)

    [record] = [r for r in caplog.records if r.msg == "email_send_failed"]
    assert record.levelno == logging.ERROR
    assert (record.notification_id, record.error_code) == (
        str(notification.id),
        "smtp_recipient_refused",
    )
    assert record.provider == "fake"
    assert not record.exc_info  # a known failure: the code says it all, no traceback


def test_a_template_that_no_longer_renders_fails_without_sending(make, fake_provider):
    notification = make(context={"customer_name": "John"})  # order_id and amount are missing

    deliver(notification.id)

    notification = reloaded(notification)
    assert notification.status == Status.FAILED
    assert notification.last_error_code == "template_error"
    assert fake_provider.sends_for(notification.id) == 0


def test_an_unexpected_error_fails_the_row_and_logs_the_traceback(
    make, fake_provider, mocker, caplog
):
    notification = make()
    mocker.patch.object(fake_provider, "send", autospec=True, side_effect=RuntimeError("bug"))

    deliver(notification.id)

    notification = reloaded(notification)
    assert (notification.status, notification.last_error_code) == (
        Status.FAILED,
        "unhandled_error",
    )
    [record] = [r for r in caplog.records if r.msg == "email_send_failed"]
    assert record.levelno == logging.ERROR
    assert record.exc_info is not None


def test_a_misconfigured_provider_fails_the_row_instead_of_leaving_it_processing(make, settings):
    settings.EMAIL_PROVIDER = "carrier-pigeon"
    notification = make()

    deliver(notification.id)

    notification = reloaded(notification)
    assert (notification.status, notification.last_error_code) == (
        Status.FAILED,
        "unhandled_error",
    )


# --- Idempotency: only a QUEUED row is sent, and only once -------------------------------------


@pytest.mark.parametrize(
    "status",
    [Status.PENDING, Status.PROCESSING, Status.SENT, Status.FAILED, Status.CANCELLED],
)
def test_a_notification_that_is_not_queued_is_left_alone(make, fake_provider, status):
    notification = make(status=status)

    deliver(notification.id)

    notification = reloaded(notification)
    assert notification.status == status
    assert notification.attempt_count == 0
    assert fake_provider.sends_for(notification.id) == 0


def test_delivering_twice_sends_once(make, fake_provider):
    notification = make()

    deliver(notification.id)
    deliver(notification.id)

    assert fake_provider.sends_for(notification.id) == 1
    assert reloaded(notification).attempt_count == 1


def test_an_unknown_id_is_a_no_op(fake_provider):
    deliver("00000000-0000-0000-0000-000000000000")


def test_a_status_changed_during_the_send_is_not_overwritten(make, fake_provider, mocker, caplog):
    """If something else moved the row while the email was out, deliver() keeps its hands off."""
    notification = make()
    real_send = fake_provider.send

    def cancel_then_send(message):
        Notification.objects.filter(pk=notification.pk).update(status=Status.CANCELLED)
        return real_send(message)

    mocker.patch.object(fake_provider, "send", side_effect=cancel_then_send)

    deliver(notification.id)

    assert reloaded(notification).status == Status.CANCELLED
    [record] = [r for r in caplog.records if r.msg == "delivery_result_not_recorded"]
    assert record.levelno == logging.WARNING


# --- Logging: IDs only (rules.md §8) -----------------------------------------------------------


def test_logs_carry_ids_but_no_personal_data(make, fake_provider, caplog):
    caplog.set_level(logging.DEBUG)
    notification = make()

    deliver(notification.id)

    [record] = [r for r in caplog.records if r.msg == "email_sent"]
    assert record.levelno == logging.INFO
    assert (record.notification_id, record.provider) == (str(notification.id), "fake")
    assert record.duration_ms >= 0
    logged = caplog.text + " ".join(str(vars(r)) for r in caplog.records)
    for private in (RECIPIENT, "John", "ORD-1001", "2500", "Your order"):
        assert private not in logged


# --- send_now(): the Phase 1 stand-in for the outbox publish ---------------------------------


def test_send_now_queues_then_delivers(make, fake_provider):
    notification = make(status=Status.PENDING)

    send_now(notification.id)

    notification = reloaded(notification)
    assert notification.status == Status.SENT
    assert fake_provider.sends_for(notification.id) == 1
    assert notification.queued_at <= notification.processing_started_at <= notification.sent_at


@pytest.mark.parametrize("status", [Status.QUEUED, Status.SENT, Status.CANCELLED])
def test_send_now_only_takes_a_pending_notification(make, fake_provider, status):
    notification = make(status=status)

    send_now(notification.id)

    assert reloaded(notification).status == status
    assert fake_provider.sends_for(notification.id) == 0


def test_attempt_count_adds_to_the_stored_value(make, fake_provider):
    notification = make()
    Notification.objects.filter(pk=notification.pk).update(attempt_count=F("attempt_count") + 2)

    deliver(notification.id)

    assert reloaded(notification).attempt_count == 3
