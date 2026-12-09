"""The startup check of the OTP settings (config/settings/base.py, "OTP" block).

OtpConfig.ready() runs it in every process that loads Django (API, workers, manage.py), so a
missing key or an out-of-range policy stops the process at once, never at the first OTP
(rules.md §7.4). Reads settings only; no I/O.
"""

import re

from cryptography.fernet import Fernet
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

MIN_HASH_SECRET_LENGTH = 32
# Purposes appear in Redis key names: short, lowercase, no separators.
_PURPOSE = re.compile(r"[a-z][a-z0-9_]{0,49}")

_HINT_HASH_KEY = 'python -c "import secrets; print(secrets.token_hex(32))"'
_HINT_FERNET_KEY = (
    'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
)


def check_settings() -> None:
    """Raise ImproperlyConfigured for an unusable OTP setting."""
    _check_keys()
    _check_policy()


def _check_keys() -> None:
    secret, key = settings.OTP_HASH_SECRET, settings.OTP_ENCRYPTION_KEY
    if len(secret) < MIN_HASH_SECRET_LENGTH:
        raise ImproperlyConfigured(
            f"OTP_HASH_SECRET must be at least {MIN_HASH_SECRET_LENGTH} characters. "
            f"Generate one with: {_HINT_HASH_KEY}"
        )
    try:
        Fernet(key)
    except TypeError, ValueError:
        raise ImproperlyConfigured(
            f"OTP_ENCRYPTION_KEY must be a Fernet key. Generate one with: {_HINT_FERNET_KEY}"
        ) from None
    if secret == key:
        raise ImproperlyConfigured("OTP_HASH_SECRET and OTP_ENCRYPTION_KEY must differ.")


def _check_policy() -> None:
    ttl, low, high = (
        settings.OTP_TTL_SECONDS,
        settings.OTP_TTL_MIN_SECONDS,
        settings.OTP_TTL_MAX_SECONDS,
    )
    if not low <= ttl <= high:
        raise ImproperlyConfigured(f"OTP_TTL_SECONDS must be between {low} and {high}; got {ttl}.")
    if settings.OTP_MAX_ATTEMPTS < 1:
        raise ImproperlyConfigured("OTP_MAX_ATTEMPTS must be at least 1.")
    if settings.OTP_RESEND_COOLDOWN_SECONDS < 0:
        raise ImproperlyConfigured("OTP_RESEND_COOLDOWN_SECONDS must be 0 (off) or more.")
    if settings.OTP_MAX_SENDS_PER_HOUR < 1:
        raise ImproperlyConfigured("OTP_MAX_SENDS_PER_HOUR must be at least 1.")
    purposes = settings.OTP_PURPOSES
    if not purposes or not all(_PURPOSE.fullmatch(purpose) for purpose in purposes):
        raise ImproperlyConfigured(
            "OTP_PURPOSES must list lowercase names such as login,password_reset."
        )
