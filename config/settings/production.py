"""Production settings: fail-fast validation and security hardening.

Selected by default in config/wsgi.py and config/asgi.py.
"""

from decouple import Csv, config
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = config("DEBUG", default=False, cast=bool)

# No default here, unlike base.py: production must list its real host names.
ALLOWED_HOSTS = config("ALLOWED_HOSTS", default="", cast=Csv())


# ============================================================
# ENVIRONMENT VALIDATION
# ============================================================

if DEBUG:
    raise ImproperlyConfigured("DEBUG must be False in production.")

if not ALLOWED_HOSTS:
    raise ImproperlyConfigured("ALLOWED_HOSTS must be configured in production.")

# Machines read production logs: JSON unless LOG_FORMAT says otherwise.
LOG_FORMAT = config("LOG_FORMAT", default="json")
LOGGING["formatters"]["structured"]["log_format"] = LOG_FORMAT  # noqa: F405

# console prints emails and fake drops them: neither may ever run in production.
if EMAIL_PROVIDER not in {"smtp", "ses"}:  # noqa: F405
    raise ImproperlyConfigured(
        "EMAIL_PROVIDER must be smtp or ses in production; "
        f"{EMAIL_PROVIDER!r} never delivers email."  # noqa: F405
    )


# ============================================================
# SECURITY CONFIGURATION
# ============================================================

SECURE_SSL_REDIRECT = config(
    "SECURE_SSL_REDIRECT",
    default=False,
    cast=bool,
)

SESSION_COOKIE_SECURE = True

CSRF_COOKIE_SECURE = True

SECURE_CONTENT_TYPE_NOSNIFF = True

SECURE_HSTS_SECONDS = config(
    "SECURE_HSTS_SECONDS",
    default=31536000,
    cast=int,
)

SECURE_HSTS_INCLUDE_SUBDOMAINS = config(
    "SECURE_HSTS_INCLUDE_SUBDOMAINS",
    default=True,
    cast=bool,
)

SECURE_HSTS_PRELOAD = config(
    "SECURE_HSTS_PRELOAD",
    default=False,
    cast=bool,
)
