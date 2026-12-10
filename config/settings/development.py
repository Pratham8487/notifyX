"""Local development settings (the default for manage.py)."""

import base64
import hashlib
import hmac

from decouple import config

from .base import *  # noqa: F403

DEBUG = config("DEBUG", default=True, cast=bool)

# The compose Prometheus reads the API's /metrics through this host name (the API runs on the
# host, Prometheus in a container). Development only.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, "host.docker.internal"]  # noqa: F405


# ============================================================
# OTP keys: values in .env win
# ============================================================

# Without them, derive stable development-only keys from SECRET_KEY, so a fresh checkout works
# and the API and the Docker workers (same .env) agree. Each key has its own label, so they
# differ from each other and from SECRET_KEY. Production has no fallback: OtpConfig.ready()
# refuses to start without real keys.


def _derive_key(label: bytes) -> bytes:
    return hmac.new(SECRET_KEY.encode(), label, hashlib.sha256).digest()  # noqa: F405


if not OTP_HASH_SECRET:  # noqa: F405
    OTP_HASH_SECRET = _derive_key(b"notifyx.dev.otp_hash_secret").hex()
if not OTP_ENCRYPTION_KEY:  # noqa: F405
    # A Fernet key is 32 bytes in URL-safe base64.
    OTP_ENCRYPTION_KEY = base64.urlsafe_b64encode(
        _derive_key(b"notifyx.dev.otp_encryption_key")
    ).decode()
