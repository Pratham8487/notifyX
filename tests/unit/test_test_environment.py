"""Smoke tests for the test foundation (Phase 1 task 1.2).

They prove the suite runs on the test settings, never touches development Redis databases,
real email or real AWS credentials, and uses a disposable PostgreSQL database.
"""

import logging
import os

import pytest
from django.conf import settings
from django.db import connection

from tests.helpers import assert_test_redis_db


def test_test_settings_module_is_active():
    assert settings.SETTINGS_MODULE == "config.settings.test"
    assert settings.DEBUG is False


def test_redis_uses_only_test_databases_10_to_12():
    urls = [
        settings.CELERY_BROKER_URL,
        settings.CACHES["default"]["LOCATION"],
        settings.REDIS_OTP_URL,
    ]
    assert [assert_test_redis_db(url) for url in urls] == [10, 11, 12]


def test_celery_is_never_eager():
    assert settings.CELERY_TASK_ALWAYS_EAGER is False


def test_email_goes_to_the_fake_provider():
    assert settings.EMAIL_PROVIDER == "fake"


def test_smtp_settings_hold_no_real_account():
    """A Gmail or other account in .env must never reach the tests."""
    assert (settings.SMTP_HOST, settings.SMTP_PORT) == ("localhost", 1025)
    assert (settings.SMTP_USER, settings.SMTP_PASSWORD) == ("", "")
    assert settings.DEFAULT_FROM_EMAIL.endswith("@notifyx.test")


def test_aws_credentials_are_dummies():
    assert os.environ["AWS_ACCESS_KEY_ID"] == "testing"
    assert os.environ["AWS_SECRET_ACCESS_KEY"] == "testing"


def test_otp_expiry_is_short():
    assert settings.OTP_TTL_SECONDS <= 5


def test_layer_marker_is_applied_from_the_folder_name(request):
    assert request.node.get_closest_marker("unit") is not None


def test_caplog_captures_application_logs(caplog):
    with caplog.at_level(logging.INFO, logger="apps"):
        logging.getLogger("apps.notifications").info("notification_created")

    assert "notification_created" in caplog.messages


@pytest.mark.django_db
def test_tests_run_on_a_disposable_postgresql_database():
    assert connection.vendor == "postgresql"
    assert connection.settings_dict["NAME"].startswith("test_")
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)
