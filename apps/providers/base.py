"""What every email provider shares (architecture.md §12.1, decision D9).

deliver() builds an EmailMessage, calls provider.send() and gets a SendResult back. A provider
that fails raises one of two errors, so the caller never needs to know which server it was:

- TransientProviderError: try again later (timeout, server busy, SMTP 4xx). Retried with
  backoff (apps/notifications/retry.py).
- PermanentProviderError: retrying won't help (address refused, bad credentials, SMTP 5xx).

Providers never touch the database (rules.md §4).
"""

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable

from apps.core.exceptions import NotifyXError


@dataclass(frozen=True)
class EmailMessage:
    """One rendered email. Its repr shows only the notification ID, never personal data."""

    notification_id: str
    to: str = field(repr=False)
    from_email: str = field(repr=False)
    subject: str = field(repr=False)
    html: str = field(repr=False)
    text: str = field(repr=False)


@dataclass(frozen=True)
class SendResult:
    """The provider accepted the email. `provider_message_id` matches its later events."""

    provider: str
    provider_message_id: str


@runtime_checkable
class EmailProvider(Protocol):
    name: str

    def send(self, message: EmailMessage) -> SendResult:
        """Hand the email to the provider (network). Raises a ProviderError subclass."""
        ...


class ProviderError(NotifyXError):
    """A send failed. `code` is short and safe to store in Notification.last_error_code.

    Neither the code nor the message may contain personal data or the server's reply text.
    The original exception stays available as __cause__ (raise ... from exc).
    """

    code = "provider_error"
    message = "The email provider failed."

    def __init__(
        self,
        message: str | None = None,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message, details=details)
        if code:
            self.code = code


class TransientProviderError(ProviderError):
    code = "provider_transient_error"
    message = "The email provider failed temporarily."


class PermanentProviderError(ProviderError):
    code = "provider_permanent_error"
    message = "The email provider rejected the email."
