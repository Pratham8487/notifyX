"""registry.get_provider(): the provider named by EMAIL_PROVIDER, one instance per process."""

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.providers.console import ConsoleProvider
from apps.providers.fake import FakeProvider
from apps.providers.registry import get_provider
from apps.providers.smtp import SMTPProvider


def test_tests_get_the_fake_provider():
    assert isinstance(get_provider(), FakeProvider)


def test_the_same_instance_is_returned_every_time():
    """Tests inspect the very FakeProvider that deliver() used."""
    assert get_provider() is get_provider()


@pytest.mark.parametrize(
    ("name", "provider_class"),
    [("console", ConsoleProvider), ("smtp", SMTPProvider), ("fake", FakeProvider)],
)
def test_returns_the_provider_named_by_the_setting(settings, name, provider_class):
    settings.EMAIL_PROVIDER = name
    assert isinstance(get_provider(), provider_class)


def test_an_unknown_provider_is_a_configuration_error(settings):
    settings.EMAIL_PROVIDER = "carrier-pigeon"

    with pytest.raises(ImproperlyConfigured, match="console, fake, smtp"):
        get_provider()


def test_ses_is_not_available_before_phase_4(settings):
    settings.EMAIL_PROVIDER = "ses"

    with pytest.raises(ImproperlyConfigured, match="Phase 4"):
        get_provider()
