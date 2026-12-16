"""Test settings, selected by pytest.ini.

Tests use a disposable PostgreSQL database, Redis logical databases 10-12, the fake email
provider and dummy AWS credentials, so they can never reach real services.
"""

import os

from decouple import config

from .base import *  # noqa: F403

DEBUG = False

# A fast hasher keeps tests that create users quick. Never use it outside tests.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Test-only app with a concrete model for testing apps.core base classes.
INSTALLED_APPS = [*INSTALLED_APPS, "tests.testapp"]  # noqa: F405


# ============================================================
# DATABASE
# ============================================================

# Same server as base.py. pytest-django creates test_<POSTGRES_DB> for the run and drops it
# afterwards (`--reuse-db` keeps it between local runs). Never SQLite (rules.md §3.2).


# ============================================================
# REDIS: test databases 10-12 only, never development 0-2
# ============================================================

# Redefined here (not only their source variables) because base.py will build them at
# import time. tests/conftest.py flushes these before api/integration/security/reliability
# tests and refuses any database below 10.
TEST_REDIS_URL = config("TEST_REDIS_URL", default="redis://localhost:6379")
CELERY_BROKER_URL = f"{TEST_REDIS_URL}/10"
REDIS_CACHE_URL = f"{TEST_REDIS_URL}/11"  # Django cache and rate limits
CACHES = {"default": {**CACHES["default"], "LOCATION": REDIS_CACHE_URL}}  # noqa: F405
REDIS_OTP_URL = f"{TEST_REDIS_URL}/12"
# No pause after a Redis failure: a test that simulates one must not make the next tests skip
# Redis.
REDIS_DOWN_PAUSE_SECONDS = 0

# Never eager (rules.md §3.2).
CELERY_TASK_ALWAYS_EAGER = False


# ============================================================
# EMAIL AND AWS: no real delivery, no real credentials
# ============================================================

EMAIL_PROVIDER = "fake"
FAKE_PROVIDER_LATENCY_MS = 0
# No injected faults and in-memory send records, whatever the developer's .env says.
FAKE_PROVIDER_TRANSIENT_RATE = 0.0
FAKE_PROVIDER_PERMANENT_RATE = 0.0
FAKE_PROVIDER_MODE = ""
FAKE_PROVIDER_RECORD_IN_REDIS = False

# Fixed, credential-free values, so SMTP tests never pick up a real account from .env.
DEFAULT_FROM_EMAIL = "no-reply@notifyx.test"
SMTP_HOST = "localhost"
SMTP_PORT = 1025
SMTP_USER = ""
SMTP_PASSWORD = ""
SMTP_USE_TLS = False
SMTP_TIMEOUT_SECONDS = 10

# Overwrite (not setdefault) so a real AWS profile on the machine can never be used.
os.environ["AWS_ACCESS_KEY_ID"] = "testing"
os.environ["AWS_SECRET_ACCESS_KEY"] = "testing"  # noqa: S105 - dummy, test-only value
os.environ["AWS_SESSION_TOKEN"] = "testing"  # noqa: S105 - dummy, test-only value
os.environ["AWS_DEFAULT_REGION"] = "ap-south-1"


# ============================================================
# RELIABILITY: the documented defaults, never the developer's .env values
# ============================================================

EMAIL_MAX_RETRIES = 5
OTP_MAX_RETRIES = 3
RETRY_BACKOFF_MAX_SECONDS = 600
STALE_QUEUED_SECONDS = 900
OUTBOX_BATCH_SIZE = 100


# ============================================================
# OTP: short expiry
# ============================================================

# Fixed, test-only keys: never the developer's .env values.
OTP_HASH_SECRET = "test-only-otp-hash-secret-0123456789abcdef"  # noqa: S105
OTP_ENCRYPTION_KEY = "dGVzdC1vbmx5LWZlcm5ldC1rZXktMDEyMzQ1Njc4OWE="  # noqa: S105 - Fernet format
OTP_TTL_MIN_SECONDS = 1
OTP_TTL_SECONDS = 5


# ============================================================
# LOGGING
# ============================================================

# Application loggers propagate to the root logger, where pytest's caplog captures them, and
# print nothing themselves: no handler, no level (as before base.py had a LOGGING setting).
# structlog loggers take the same route (apps/core/logging.py).
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "loggers": {"apps": {"handlers": [], "propagate": True}},
}
