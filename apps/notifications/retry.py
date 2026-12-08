"""Retry policy (architecture.md §5.3).

Phase 2 has only the startup check below; calculate_retry_delay() arrives with retries in
Phase 4.
"""

from django.core.exceptions import ImproperlyConfigured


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
