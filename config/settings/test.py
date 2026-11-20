"""Test settings, selected by pytest.ini (Phase 1 task 1.2).

Task 1.2 adds the rest: Redis databases 10-12, the fake email provider, dummy AWS
credentials and a short OTP expiry (testing-strategy.md §5.2).
"""

from .base import *  # noqa: F403

DEBUG = False

# A fast hasher keeps tests that create users quick. Never use it outside tests.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
