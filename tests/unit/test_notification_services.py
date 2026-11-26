"""apps.notifications: create_notification() and the Notification model's rules."""

import logging

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.core.exceptions import TemplateError
from apps.email_templates.services import create_version
from apps.notifications.enums import Kind, Priority, Status
from apps.notifications.models import Notification
from apps.notifications.services import create_notification
from tests.factories import EmailTemplateFactory, NotificationFactory

pytestmark = pytest.mark.django_db

CONTEXT = {"customer_name": "John", "order_id": "ORD-1001", "amount": 2500}


def create(client, **changes):
    arguments = {
        "recipient": "user@example.com",
        "template_name": "order_receipt",
        "context": CONTEXT,
        **changes,
    }
    return create_notification(client, **arguments)


# --- create_notification ---------------------------------------------------------------------


def test_creates_a_pending_standard_notification(client_app, order_receipt_template):
    notification = create(client_app, priority=Priority.HIGH)

    notification.refresh_from_db()
    assert notification.api_client == client_app
    assert notification.template == order_receipt_template
    assert (notification.status, notification.kind) == (Status.PENDING, Kind.STANDARD)
    assert notification.priority == Priority.HIGH
    assert notification.recipient == "user@example.com"
    assert notification.context == CONTEXT
    assert notification.created_at is not None
    assert notification.attempt_count == 0
    assert (notification.last_error_code, notification.provider_message_id) == ("", None)
    assert notification.queued_at is notification.sent_at is notification.failed_at is None


def test_priority_defaults_to_normal(client_app, order_receipt_template):
    assert create(client_app).priority == Priority.NORMAL


def test_context_defaults_to_an_empty_object(client_app):
    EmailTemplateFactory(
        api_client=client_app, name="plain", subject="Hi", html_body="<p>Hi</p>", text_body="Hi"
    )
    notification = create(client_app, template_name="plain", context=None)
    assert notification.context == {}


def test_the_recipient_is_stored_normalized(client_app, order_receipt_template):
    notification = create(client_app, recipient="  John.Doe@Example.COM ")
    assert notification.recipient == "John.Doe@example.com"


def test_an_invalid_recipient_is_rejected_on_the_recipient_field(
    client_app, order_receipt_template
):
    with pytest.raises(ValidationError) as excinfo:
        create(client_app, recipient="user@example.com\r\nBcc: victim@example.com")

    assert "recipient" in excinfo.value.message_dict
    assert not Notification.objects.exists()


def test_pins_the_latest_active_version(client_app, order_receipt_template):
    old = create(client_app)
    create_version(client_app, name="order_receipt", subject="v2 {{ order_id }}", text_body="v2")

    new = create(client_app)

    old.refresh_from_db()
    assert (old.template.version, new.template.version) == (1, 2)


def test_skips_an_inactive_newest_version(client_app, order_receipt_template):
    EmailTemplateFactory(
        api_client=client_app, name="order_receipt", version=2, is_active=False, text_body="x"
    )
    assert create(client_app).template == order_receipt_template


def test_an_unknown_template_is_a_template_error(client_app):
    with pytest.raises(TemplateError) as excinfo:
        create(client_app, template_name="nope")

    assert excinfo.value.message == "Template 'nope' was not found."
    assert excinfo.value.details == {"template": ["Unknown template: nope"]}


def test_another_clients_template_is_not_visible(client_app, other_client_app):
    EmailTemplateFactory(api_client=other_client_app, name="order_receipt", text_body="x")
    with pytest.raises(TemplateError, match="not found"):
        create(client_app)


def test_an_undefined_variable_is_rejected_and_nothing_is_stored(
    client_app, order_receipt_template
):
    with pytest.raises(TemplateError) as excinfo:
        create(client_app, context={"customer_name": "John", "amount": 1})

    assert excinfo.value.details == {"context": ["Missing variable: order_id"]}
    assert not Notification.objects.exists()


def test_logs_the_creation_without_personal_data(client_app, order_receipt_template, caplog):
    caplog.set_level(logging.INFO, logger="apps.notifications")

    notification = create(client_app)

    records = [r for r in caplog.records if r.getMessage() == "notification_created"]
    assert len(records) == 1
    assert records[0].notification_id == str(notification.id)
    assert records[0].client_id == str(client_app.id)
    assert "user@example.com" not in caplog.text
    assert "ORD-1001" not in caplog.text


# --- the model ---------------------------------------------------------------------------------


def test_str_shows_no_personal_data():
    notification = NotificationFactory(recipient="secret.person@example.com")
    assert str(notification) == f"Notification {notification.id} (PENDING)"


def test_newest_first_by_default():
    assert Notification._meta.ordering == ["-created_at"]


def test_a_used_template_version_cannot_be_deleted():
    notification = NotificationFactory()

    with pytest.raises(ProtectedError) as excinfo:
        notification.template.delete()

    assert set(excinfo.value.protected_objects) == {notification}


def test_a_client_with_notifications_cannot_be_deleted():
    """A system template (no owner) isolates the Notification -> APIClient protection."""
    notification = NotificationFactory(template=EmailTemplateFactory(api_client=None))

    with pytest.raises(ProtectedError) as excinfo:
        notification.api_client.delete()

    assert set(excinfo.value.protected_objects) == {notification}


@pytest.mark.parametrize(
    ("field", "value"),
    [("status", "DONE"), ("kind", "SMS"), ("priority", "URGENT")],
)
def test_the_database_rejects_unknown_enum_values(field, value):
    notification = NotificationFactory()
    with pytest.raises(IntegrityError), transaction.atomic():
        Notification.objects.filter(pk=notification.pk).update(**{field: value})


def test_provider_message_ids_are_unique_but_may_be_missing():
    NotificationFactory(provider_message_id=None)
    NotificationFactory(provider_message_id=None)
    NotificationFactory(provider_message_id="msg-1")

    with pytest.raises(IntegrityError), transaction.atomic():
        NotificationFactory(provider_message_id="msg-1")
