"""Retry policy (architecture.md §5.3; PRD FR-6.1).

Only transient errors are retried. The wait grows exponentially and is fully random below its
ceiling ("full jitter"), so emails that failed together don't all come back together:

    OTP        3 retries, up to 1 s x 2^n, capped at 10 s, never past the code's expiry
    standard   5 retries, up to 30 s x 2^n, capped at RETRY_BACKOFF_MAX_SECONDS (600 s)

`n` is the retry number, 0 for the first retry. No I/O here; check_settings() runs at startup.
"""

import random

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from apps.notifications.enums import Kind


def max_retries(kind: str) -> int:
    """Retries allowed after the first attempt."""
    return settings.OTP_MAX_RETRIES if kind == Kind.OTP else settings.EMAIL_MAX_RETRIES


def retry_ceiling(kind: str, retry_number: int) -> float:
    """The longest wait before retry `retry_number` (0 = the first retry), in seconds."""
    if retry_number < 0:
        raise ValueError("retry_number starts at 0.")
    if kind == Kind.OTP:
        base, cap = settings.OTP_RETRY_BASE_SECONDS, settings.OTP_RETRY_BACKOFF_MAX_SECONDS
    else:
        base, cap = settings.EMAIL_RETRY_BASE_SECONDS, settings.RETRY_BACKOFF_MAX_SECONDS
    # Capped exponent: 2**n must not grow without bound for a huge retry number.
    return float(min(cap, base * 2 ** min(retry_number, 32)))


def calculate_retry_delay(kind: str, retry_number: int) -> float:
    """Seconds to wait before retry `retry_number`: random between 0 and retry_ceiling()."""
    # Jitter spreads load; it protects nothing, so the plain random module is right here.
    return random.uniform(0, retry_ceiling(kind, retry_number))  # noqa: S311


def check_retry_cap(*, max_countdown: int, visibility_timeout: int) -> None:
    """Refuse a retry countdown that the broker's visibility timeout doesn't cover.

    The Redis broker redelivers a message that isn't acknowledged within
    `visibility_timeout` seconds, so a retry waiting that long or longer would run twice.
    Raises ImproperlyConfigured; no side effects.
    """
    if max_countdown >= visibility_timeout:
        raise ImproperlyConfigured(
            f"RETRY_BACKOFF_MAX_SECONDS ({max_countdown}) must be below the broker "
            f"visibility_timeout ({visibility_timeout}), or a retried task runs twice."
        )


def check_settings() -> None:
    """Refuse to start with retry, lease or outbox settings that contradict each other.

    Raises ImproperlyConfigured; no side effects.
    """
    check_retry_cap(
        max_countdown=settings.RETRY_BACKOFF_MAX_SECONDS,
        visibility_timeout=settings.CELERY_BROKER_TRANSPORT_OPTIONS["visibility_timeout"],
    )
    for name in ("EMAIL_MAX_RETRIES", "OTP_MAX_RETRIES"):
        if getattr(settings, name) < 0:
            raise ImproperlyConfigured(f"{name} must be 0 or more.")
    if settings.RETRY_BACKOFF_MAX_SECONDS < 1:
        raise ImproperlyConfigured("RETRY_BACKOFF_MAX_SECONDS must be at least 1.")
    if settings.PROCESSING_LEASE_SECONDS <= settings.CELERY_TASK_TIME_LIMIT:
        raise ImproperlyConfigured(
            f"PROCESSING_LEASE_SECONDS ({settings.PROCESSING_LEASE_SECONDS}) must exceed "
            f"CELERY_TASK_TIME_LIMIT ({settings.CELERY_TASK_TIME_LIMIT}), or a running send "
            "would be taken over and sent twice."
        )
    if settings.STALE_QUEUED_SECONDS <= settings.RETRY_BACKOFF_MAX_SECONDS:
        raise ImproperlyConfigured(
            f"STALE_QUEUED_SECONDS ({settings.STALE_QUEUED_SECONDS}) must exceed "
            f"RETRY_BACKOFF_MAX_SECONDS ({settings.RETRY_BACKOFF_MAX_SECONDS}), or an email "
            "waiting for its retry would be sent early."
        )
    if settings.OUTBOX_BATCH_SIZE < 1 or settings.OUTBOX_POLL_INTERVAL_SECONDS <= 0:
        raise ImproperlyConfigured(
            "OUTBOX_BATCH_SIZE must be at least 1 and OUTBOX_POLL_INTERVAL_SECONDS above 0."
        )
    for name in ("FAKE_PROVIDER_TRANSIENT_RATE", "FAKE_PROVIDER_PERMANENT_RATE"):
        if not 0 <= getattr(settings, name) <= 1:
            raise ImproperlyConfigured(f"{name} must be between 0 and 1.")
    if settings.FAKE_PROVIDER_MODE not in ("", "timeout", "accept_then_timeout"):
        raise ImproperlyConfigured(
            "FAKE_PROVIDER_MODE must be empty, timeout or accept_then_timeout; "
            f"got {settings.FAKE_PROVIDER_MODE!r}."
        )
