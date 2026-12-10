"""SMTPProvider: Django's SMTP backend, with every failure mapped to Transient or Permanent.

The network boundary, smtplib.SMTP, is mocked (rules.md §10: mock only at boundaries). A real
send to Mailpit is the manual acceptance check in phases.md (Phase 1, criterion 2).
"""

import email
import logging
import smtplib
import socket
import ssl

import pytest
from django.core.mail.utils import DNS_NAME

from apps.providers.base import PermanentProviderError, TransientProviderError
from apps.providers.smtp import SMTPProvider
from tests.helpers import make_email_message

RECIPIENT = "user@example.com"


@pytest.fixture
def smtp_class(mocker, settings):
    """The mocked smtplib.SMTP class, with the SMTP settings pinned for each test."""
    settings.SMTP_HOST = "mail.example.test"
    settings.SMTP_PORT = 2525
    settings.SMTP_USER = ""
    settings.SMTP_PASSWORD = ""
    settings.SMTP_USE_TLS = False
    settings.SMTP_TIMEOUT_SECONDS = 7
    # Django asks the OS for this host's name when it connects; keep tests off the network.
    mocker.patch.object(DNS_NAME, "get_fqdn", return_value="worker.notifyx.test")
    smtp_class = mocker.patch("smtplib.SMTP", autospec=True)
    # What the server's EHLO answer offers (an instance attribute, so autospec has none).
    smtp_class.return_value.esmtp_features = {"auth": "LOGIN PLAIN XOAUTH2"}
    return smtp_class


def sent_mime(smtp_class) -> email.message.Message:
    """The message Django handed to sendmail(), parsed back."""
    from_address, recipients, raw = smtp_class.return_value.sendmail.call_args.args
    assert (from_address, recipients) == ("shop@example.com", [RECIPIENT])
    return email.message_from_bytes(raw)


def test_sends_one_email_through_the_configured_server(smtp_class):
    result = SMTPProvider().send(make_email_message())

    smtp_class.assert_called_once_with(
        "mail.example.test", 2525, local_hostname="worker.notifyx.test", timeout=7
    )
    smtp = smtp_class.return_value
    smtp.sendmail.assert_called_once()
    smtp.starttls.assert_not_called()
    smtp.login.assert_not_called()
    smtp.quit.assert_called_once_with()
    assert result.provider == "smtp"


def test_the_email_has_a_text_and_an_html_part(smtp_class):
    result = SMTPProvider().send(make_email_message())

    mime = sent_mime(smtp_class)
    assert mime["Subject"] == "Your order ORD-1001"
    assert (mime["From"], mime["To"]) == ("shop@example.com", RECIPIENT)
    assert mime.get_content_type() == "multipart/alternative"
    parts = {
        part.get_content_type(): part.get_payload(decode=True).decode()
        for part in mime.walk()
        if not part.is_multipart()
    }
    assert parts["text/plain"].strip() == "Hi John"
    assert parts["text/html"].strip() == "<p>Hi John</p>"
    assert mime["Message-ID"] == f"<{result.provider_message_id}>"
    assert result.provider_message_id.endswith("@example.com")


@pytest.mark.parametrize(
    ("html", "text", "content_type"),
    [("<p>Hi</p>", "", "text/html"), ("", "Hi", "text/plain")],
)
def test_an_email_with_one_body_is_a_single_part(smtp_class, html, text, content_type):
    SMTPProvider().send(make_email_message(html=html, text=text))

    mime = sent_mime(smtp_class)
    assert mime.get_content_type() == content_type
    assert mime.get_payload(decode=True).decode().strip() in ("<p>Hi</p>", "Hi")


def test_every_send_gets_a_new_message_id(smtp_class):
    provider = SMTPProvider()
    message = make_email_message()
    assert provider.send(message).provider_message_id != provider.send(message).provider_message_id


def test_uses_starttls_and_login_when_configured(smtp_class, settings):
    settings.SMTP_USE_TLS = True
    settings.SMTP_USER = "mailer@example.com"
    settings.SMTP_PASSWORD = "app-password"

    SMTPProvider().send(make_email_message())

    smtp = smtp_class.return_value
    smtp.starttls.assert_called_once()
    # One AUTH mechanism, by the provider itself: never smtplib.login(), which would try a
    # second mechanism on a connection the server closed after refusing the first.
    smtp.auth.assert_called_once_with("PLAIN", smtp.auth_plain)
    smtp.login.assert_not_called()
    assert (smtp.user, smtp.password) == ("mailer@example.com", "app-password")


def test_login_falls_back_to_the_login_mechanism(smtp_class, settings):
    settings.SMTP_USER, settings.SMTP_PASSWORD = "mailer@example.com", "app-password"
    smtp = smtp_class.return_value
    smtp.esmtp_features = {"auth": "LOGIN XOAUTH2"}

    SMTPProvider().send(make_email_message())

    smtp.auth.assert_called_once_with("LOGIN", smtp.auth_login)


def test_no_login_is_possible_without_an_offered_mechanism(smtp_class, settings):
    """Gmail before STARTTLS offers no AUTH at all: a setup error, never retried."""
    settings.SMTP_USER, settings.SMTP_PASSWORD = "mailer@example.com", "app-password"
    smtp = smtp_class.return_value
    smtp.esmtp_features = {}

    with pytest.raises(PermanentProviderError) as raised:
        SMTPProvider().send(make_email_message())

    assert raised.value.code == "smtp_not_supported"
    smtp.auth.assert_not_called()
    smtp.sendmail.assert_not_called()


def test_refused_credentials_fail_once_and_are_never_hidden(smtp_class, settings):
    """Regression (2026-12-10): Gmail answers 535 and closes the connection. smtplib.login()
    then tried a second mechanism and reported "connection closed", a retryable error."""
    settings.SMTP_USER, settings.SMTP_PASSWORD = "mailer@example.com", "wrong"
    smtp = smtp_class.return_value
    smtp.auth.side_effect = [
        smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted"),
        smtplib.SMTPServerDisconnected("Connection unexpectedly closed"),
    ]

    with pytest.raises(PermanentProviderError) as raised:
        SMTPProvider().send(make_email_message())

    assert raised.value.code == "smtp_auth_failed"
    assert smtp.auth.call_count == 1
    smtp.sendmail.assert_not_called()
    smtp.quit.assert_called_once_with()


def test_check_login_sends_nothing(smtp_class, settings):
    settings.SMTP_USER, settings.SMTP_PASSWORD = "mailer@example.com", "app-password"
    smtp = smtp_class.return_value

    SMTPProvider().check_login()

    smtp.auth.assert_called_once()
    smtp.sendmail.assert_not_called()
    smtp.quit.assert_called_once_with()

    smtp.auth.side_effect = smtplib.SMTPAuthenticationError(535, b"Bad credentials")
    with pytest.raises(PermanentProviderError) as raised:
        SMTPProvider().check_login()
    assert raised.value.code == "smtp_auth_failed"


# --- Failures: Transient (retry later, Phase 4) or Permanent (never retry) -------------------

# LOGIN is the provider's single AUTH exchange (smtplib.SMTP.auth).
CONNECT, STARTTLS, LOGIN, SENDMAIL = "connect", "starttls", "auth", "sendmail"

FAILURES = [
    # Could not reach or keep the server.
    (CONNECT, ConnectionRefusedError(), TransientProviderError, "smtp_connection_error"),
    (
        CONNECT,
        socket.gaierror(11001, "getaddrinfo failed"),
        TransientProviderError,
        "smtp_connection_error",
    ),
    (CONNECT, TimeoutError(), TransientProviderError, "smtp_timeout"),
    (
        CONNECT,
        smtplib.SMTPConnectError(421, b"Too busy"),
        TransientProviderError,
        "smtp_temporary_error",
    ),
    (
        CONNECT,
        smtplib.SMTPConnectError(554, b"No service"),
        PermanentProviderError,
        "smtp_rejected",
    ),
    (STARTTLS, ssl.SSLError("handshake failed"), TransientProviderError, "smtp_connection_error"),
    (
        STARTTLS,
        smtplib.SMTPNotSupportedError("STARTTLS extension not supported by server."),
        PermanentProviderError,
        "smtp_not_supported",
    ),
    (
        SENDMAIL,
        smtplib.SMTPServerDisconnected("Connection unexpectedly closed"),
        TransientProviderError,
        "smtp_connection_error",
    ),
    (SENDMAIL, TimeoutError(), TransientProviderError, "smtp_timeout"),
    # The server answered with an error code: 4xx means "try later", 5xx means "no".
    (
        LOGIN,
        smtplib.SMTPAuthenticationError(535, b"Bad credentials"),
        PermanentProviderError,
        "smtp_auth_failed",
    ),
    (
        LOGIN,
        smtplib.SMTPAuthenticationError(454, b"Temporary auth failure"),
        TransientProviderError,
        "smtp_temporary_error",
    ),
    (
        SENDMAIL,
        smtplib.SMTPRecipientsRefused({RECIPIENT: (550, b"No such user")}),
        PermanentProviderError,
        "smtp_recipient_refused",
    ),
    (
        SENDMAIL,
        smtplib.SMTPRecipientsRefused({RECIPIENT: (450, b"Mailbox busy")}),
        TransientProviderError,
        "smtp_recipient_deferred",
    ),
    (
        SENDMAIL,
        smtplib.SMTPSenderRefused(553, b"Sender not allowed", "shop@example.com"),
        PermanentProviderError,
        "smtp_sender_refused",
    ),
    (
        SENDMAIL,
        smtplib.SMTPSenderRefused(451, b"Try again", "shop@example.com"),
        TransientProviderError,
        "smtp_sender_deferred",
    ),
    (
        SENDMAIL,
        smtplib.SMTPDataError(552, b"Message too big"),
        PermanentProviderError,
        "smtp_rejected",
    ),
    (
        SENDMAIL,
        smtplib.SMTPDataError(451, b"Local error"),
        TransientProviderError,
        "smtp_temporary_error",
    ),
    # Anything else smtplib raises is a setup problem; retrying would not fix it.
    (
        LOGIN,
        smtplib.SMTPException("No suitable authentication method found."),
        PermanentProviderError,
        "smtp_error",
    ),
]


def fail_at(smtp_class, settings, step, error):
    settings.SMTP_USE_TLS = True
    settings.SMTP_USER = "mailer@example.com"
    settings.SMTP_PASSWORD = "app-password"
    if step == CONNECT:
        smtp_class.side_effect = error
    else:
        getattr(smtp_class.return_value, step).side_effect = error


@pytest.mark.parametrize(("step", "error", "error_class", "code"), FAILURES)
def test_failures_are_classified(smtp_class, settings, step, error, error_class, code):
    fail_at(smtp_class, settings, step, error)

    with pytest.raises(error_class) as raised:
        SMTPProvider().send(make_email_message())

    assert raised.value.code == code
    assert raised.value.__cause__ is error


@pytest.mark.parametrize(("step", "error", "error_class", "code"), FAILURES)
def test_errors_carry_no_personal_data_or_server_text(
    smtp_class, settings, step, error, error_class, code
):
    """Only the code is stored (last_error_code); server replies can contain addresses."""
    fail_at(smtp_class, settings, step, error)

    with pytest.raises(error_class) as raised:
        SMTPProvider().send(make_email_message())

    shown = f"{raised.value} {raised.value.details}"
    for private in (RECIPIENT, "shop@example.com", "No such user", "Bad credentials"):
        assert private not in shown


def test_the_connection_is_closed_after_a_failed_send(smtp_class):
    smtp = smtp_class.return_value
    smtp.sendmail.side_effect = smtplib.SMTPDataError(552, b"Message too big")

    with pytest.raises(PermanentProviderError):
        SMTPProvider().send(make_email_message())

    smtp.quit.assert_called_once_with()


def test_a_failed_quit_after_the_server_accepted_still_counts_as_sent(smtp_class, caplog):
    """The email is already accepted; reporting a failure here would make Phase 4 resend it."""
    smtp_class.return_value.quit.side_effect = smtplib.SMTPResponseException(421, b"Bye")

    result = SMTPProvider().send(make_email_message())

    assert result.provider == "smtp"
    [record] = [r for r in caplog.records if r.msg == "smtp_close_failed"]
    assert record.levelno == logging.WARNING
    assert RECIPIENT not in caplog.text
