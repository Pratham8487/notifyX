"""get_provider(): the email provider named by settings.EMAIL_PROVIDER.

One instance per provider per process, so tests inspect the same FakeProvider that deliver()
used. Providers read their settings when they send, so a cached instance never goes stale.
"""

import threading

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.providers.base import EmailProvider
from apps.providers.console import ConsoleProvider
from apps.providers.fake import FakeProvider
from apps.providers.smtp import SMTPProvider

PROVIDERS: dict[str, type[EmailProvider]] = {
    "console": ConsoleProvider,
    "fake": FakeProvider,
    "smtp": SMTPProvider,
}

_instances: dict[str, EmailProvider] = {}
_lock = threading.Lock()


def get_provider() -> EmailProvider:
    """Return the configured provider. Raises ImproperlyConfigured for an unknown name."""
    name = settings.EMAIL_PROVIDER
    if name not in PROVIDERS:
        if name == "ses":
            raise ImproperlyConfigured(
                "EMAIL_PROVIDER 'ses' is not built: Amazon SES is deferred (phases.md task 4.5)."
            )
        raise ImproperlyConfigured(
            f"EMAIL_PROVIDER must be one of {', '.join(sorted(PROVIDERS))}; got {name!r}."
        )
    with _lock:
        if name not in _instances:
            _instances[name] = PROVIDERS[name]()
        return _instances[name]
