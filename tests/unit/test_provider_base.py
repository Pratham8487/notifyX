"""apps.providers.base: the message, the result, the protocol and the two error classes."""

import dataclasses

import pytest

from apps.core.exceptions import NotifyXError
from apps.providers.base import (
    EmailProvider,
    PermanentProviderError,
    ProviderError,
    SendResult,
    TransientProviderError,
)
from apps.providers.console import ConsoleProvider
from apps.providers.fake import FakeProvider
from apps.providers.smtp import SMTPProvider
from tests.helpers import make_email_message as make_message


@pytest.mark.parametrize("error_class", [TransientProviderError, PermanentProviderError])
def test_provider_errors_are_notifyx_errors_with_a_safe_code(error_class):
    error = error_class("Recipient refused.", code="smtp_recipient_refused")

    assert isinstance(error, ProviderError)
    assert isinstance(error, NotifyXError)
    assert error.code == "smtp_recipient_refused"
    assert error.message == "Recipient refused."


@pytest.mark.parametrize(
    ("error_class", "code"),
    [
        (TransientProviderError, "provider_transient_error"),
        (PermanentProviderError, "provider_permanent_error"),
    ],
)
def test_provider_errors_have_a_default_code(error_class, code):
    assert error_class().code == code


def test_transient_and_permanent_are_distinct():
    assert not issubclass(TransientProviderError, PermanentProviderError)
    assert not issubclass(PermanentProviderError, TransientProviderError)


def test_the_message_repr_hides_personal_data():
    """A message that ends up in a log or traceback must not leak the email (rules.md §8)."""
    message = make_message()

    shown = repr(message)

    assert message.notification_id in shown
    for private in ("user@example.com", "Your order", "Hi John"):
        assert private not in shown


def test_message_and_result_are_immutable():
    message = make_message()
    result = SendResult(provider="fake", provider_message_id="fake-1")

    with pytest.raises(dataclasses.FrozenInstanceError):
        message.to = "other@example.com"
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.provider_message_id = "other"


@pytest.mark.parametrize(
    ("provider_class", "name"),
    [(ConsoleProvider, "console"), (SMTPProvider, "smtp"), (FakeProvider, "fake")],
)
def test_every_provider_satisfies_the_protocol(provider_class, name):
    provider = provider_class()
    assert isinstance(provider, EmailProvider)
    assert provider.name == name
