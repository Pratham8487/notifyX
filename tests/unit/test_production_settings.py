"""config/settings/production.py refuses providers that never deliver email (console, fake).

Each case imports the production settings in a fresh interpreter, with every variable it
reads set explicitly (environment variables win over .env), so the test's own settings and
the developer's .env can't leak in.
"""

import os
import subprocess
import sys

import pytest
from django.conf import settings

PRODUCTION_ENV = {
    "SECRET_KEY": "test-only-secret-key",
    "DEBUG": "False",
    "ALLOWED_HOSTS": "notifyx.example.com",
    "POSTGRES_DB": "notifyx_db",
    "POSTGRES_USER": "notifyx",
    "POSTGRES_PASSWORD": "test-only-password",
}


def import_production_settings(email_provider: str) -> subprocess.CompletedProcess:
    env = {**os.environ, **PRODUCTION_ENV, "EMAIL_PROVIDER": email_provider}
    env.pop("DJANGO_SETTINGS_MODULE", None)
    return subprocess.run(  # noqa: S603 - fixed arguments, our own interpreter
        [sys.executable, "-c", "import config.settings.production"],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize("provider", ["console", "fake"])
def test_production_refuses_providers_that_never_deliver(provider):
    result = import_production_settings(provider)

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert "EMAIL_PROVIDER must be smtp or ses in production" in result.stderr


def test_production_accepts_smtp():
    result = import_production_settings("smtp")
    assert result.returncode == 0, result.stderr
