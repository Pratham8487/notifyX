"""SMTPProvider: sends through an SMTP server with Django's own mail classes.

In development the server is Mailpit (localhost:1025, inbox at http://localhost:8025). Any
other SMTP account (Gmail with an App Password, a company server) only needs the SMTP_*
settings. Every smtplib or socket error becomes a Transient or Permanent ProviderError whose
code says what happened; the server's reply is never copied into it, because it can contain
email addresses.

The login is done here, with one AUTH mechanism, not by smtplib.login(): that tries the next
mechanism when the server refuses the first, and a server that closes the connection after a
refusal (Gmail does) then answers the second try with "connection closed". Wrong credentials
would so look like a network problem and be retried, instead of failing once as
smtp_auth_failed.
"""

import logging
import smtplib
from email.utils import make_msgid, parseaddr

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection

from apps.providers.base import (
    EmailMessage,
    PermanentProviderError,
    ProviderError,
    SendResult,
    TransientProviderError,
)

logger = logging.getLogger(__name__)

SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
# Tried in this order; the first one the server offers is the only one used.
AUTH_MECHANISMS = ("PLAIN", "LOGIN")


def new_message_id(from_email: str) -> str:
    """A unique Message-ID (without angle brackets) in the sender's domain."""
    domain = parseaddr(from_email)[1].rpartition("@")[2] or "notifyx.local"
    return make_msgid(domain=domain).strip("<>")


def build_email(message: EmailMessage, *, message_id: str) -> EmailMultiAlternatives:
    """The MIME email for `message`: text and HTML as alternatives, or the one body there is."""
    email = EmailMultiAlternatives(
        subject=message.subject,
        body=message.text or message.html,
        from_email=message.from_email,
        to=[message.to],
        headers={"Message-ID": f"<{message_id}>"},
    )
    if message.text and message.html:
        email.attach_alternative(message.html, "text/html")
    elif message.html:
        email.content_subtype = "html"
    return email


class SMTPProvider:
    name = "smtp"

    def send(self, message: EmailMessage) -> SendResult:
        """Send one email over SMTP (network; at most SMTP_TIMEOUT_SECONDS per socket wait).

        Settings are read on every send, so one instance serves the whole process.
        Raises TransientProviderError or PermanentProviderError.
        """
        message_id = new_message_id(message.from_email)
        connection = self._new_connection()
        # Opened here, so send_messages() doesn't close it: a failed QUIT after the server
        # accepted the email must not be reported as a failed send (it would be resent).
        try:
            self._open(connection)
            connection.send_messages([build_email(message, message_id=message_id)])
        except OSError as exc:  # smtplib.SMTPException and socket errors are OSErrors
            self._close(connection)
            raise classify_smtp_error(exc) from exc
        self._close(connection)
        return SendResult(provider=self.name, provider_message_id=message_id)

    def check_login(self) -> None:
        """Connect and log in with the configured account, then disconnect: nothing is sent.

        For checking the SMTP_* settings. Raises TransientProviderError or
        PermanentProviderError like send(), e.g. smtp_auth_failed for wrong credentials.
        """
        connection = self._new_connection()
        try:
            self._open(connection)
        except OSError as exc:
            raise classify_smtp_error(exc) from exc
        finally:
            self._close(connection)

    @staticmethod
    def _new_connection():
        """Django's SMTP backend without credentials: it connects and starts TLS, and the
        login is _open()'s."""
        return get_connection(
            SMTP_BACKEND,
            host=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            username="",
            password="",
            use_tls=settings.SMTP_USE_TLS,
            timeout=settings.SMTP_TIMEOUT_SECONDS,
        )

    @staticmethod
    def _open(connection) -> None:
        """Connect (with STARTTLS if configured), then log in if an account is configured."""
        connection.open()
        if settings.SMTP_USER and settings.SMTP_PASSWORD:
            login(connection.connection, settings.SMTP_USER, settings.SMTP_PASSWORD)

    @staticmethod
    def _close(connection) -> None:
        try:
            connection.close()
        except OSError as exc:
            logger.warning("smtp_close_failed", extra={"error_type": type(exc).__name__})


def login(smtp: smtplib.SMTP, user: str, password: str) -> None:
    """Authenticate with exactly one mechanism: the first of AUTH_MECHANISMS the server offers.

    Raises smtplib.SMTPAuthenticationError with the server's own answer (535 for wrong
    credentials), or SMTPNotSupportedError if the server offers neither mechanism (for
    example before STARTTLS, where Gmail offers no login at all). Network: one AUTH exchange.
    """
    smtp.ehlo_or_helo_if_needed()
    offered = smtp.esmtp_features.get("auth", "").split()
    mechanism = next((name for name in AUTH_MECHANISMS if name in offered), None)
    if mechanism is None:
        raise smtplib.SMTPNotSupportedError(
            "The server offers no supported SMTP AUTH mechanism (PLAIN or LOGIN)."
        )
    smtp.user, smtp.password = user, password
    smtp.auth(mechanism, getattr(smtp, f"auth_{mechanism.lower()}"))


def classify_smtp_error(exc: OSError) -> ProviderError:
    """Map an smtplib or socket error to a ProviderError (4xx and network: Transient)."""
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        codes = [code for code, _reply in exc.recipients.values()]
        return _by_reply_code(
            min(codes, default=550), "smtp_recipient_deferred", "smtp_recipient_refused"
        )
    if isinstance(exc, smtplib.SMTPSenderRefused):
        return _by_reply_code(exc.smtp_code, "smtp_sender_deferred", "smtp_sender_refused")
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return _by_reply_code(exc.smtp_code, "smtp_temporary_error", "smtp_auth_failed")
    if isinstance(exc, smtplib.SMTPResponseException):
        return _by_reply_code(exc.smtp_code, "smtp_temporary_error", "smtp_rejected")
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return TransientProviderError(
            "The SMTP server closed the connection.", code="smtp_connection_error"
        )
    if isinstance(exc, smtplib.SMTPNotSupportedError):
        return PermanentProviderError(
            "The SMTP server does not support a required feature.", code="smtp_not_supported"
        )
    if isinstance(exc, smtplib.SMTPException):
        return PermanentProviderError("The SMTP exchange failed.", code="smtp_error")
    if isinstance(exc, TimeoutError):
        return TransientProviderError(
            "The SMTP server did not answer in time.", code="smtp_timeout"
        )
    return TransientProviderError(
        "Could not connect to the SMTP server.", code="smtp_connection_error"
    )


def _by_reply_code(reply_code: int, transient_code: str, permanent_code: str) -> ProviderError:
    if 400 <= reply_code < 500:
        return TransientProviderError(
            f"The SMTP server answered {reply_code}.", code=transient_code
        )
    return PermanentProviderError(f"The SMTP server answered {reply_code}.", code=permanent_code)
