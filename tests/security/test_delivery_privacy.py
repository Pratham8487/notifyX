"""Sending never leaks the email: no recipient, context, subject or body in logs or errors.

rules.md §8: logs carry IDs, the provider and error codes only. A provider's reply can contain
email addresses, so only our own short code is stored in last_error_code.
"""

import logging
import smtplib

import pytest

from apps.notifications.models import Notification
from apps.providers.smtp import classify_smtp_error

pytestmark = pytest.mark.django_db

URL = "/api/v1/notifications/"
PRIVATE = ("user@example.com", "John", "ORD-1001", "2500", "Your order", "you paid")


def everything_logged(caplog) -> str:
    return caplog.text + " ".join(str(vars(record)) for record in caplog.records)


def test_a_successful_send_logs_no_personal_data(
    auth_client, order_receipt_template, notification_payload, fake_provider, caplog
):
    caplog.set_level(logging.DEBUG)

    response = auth_client.post(URL, notification_payload, format="json")

    assert response.json()["status"] == "SENT"
    logged = everything_logged(caplog)
    for private in PRIVATE:
        assert private not in logged


def test_a_refused_recipient_stores_only_a_safe_code(
    auth_client, order_receipt_template, notification_payload, fake_provider, mocker, caplog
):
    caplog.set_level(logging.DEBUG)
    server_reply = smtplib.SMTPRecipientsRefused(
        {"user@example.com": (550, b"5.1.1 <user@example.com>: no such user")}
    )
    mocker.patch.object(
        fake_provider, "send", autospec=True, side_effect=classify_smtp_error(server_reply)
    )

    response = auth_client.post(URL, notification_payload, format="json")

    notification = Notification.objects.get(pk=response.json()["id"])
    assert notification.last_error_code == "smtp_recipient_refused"
    detail = auth_client.get(f"{URL}{notification.id}/").content.decode()
    assert "no such user" not in detail
    logged = everything_logged(caplog)
    for private in (*PRIVATE, "no such user"):
        assert private not in logged
