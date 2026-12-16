"""Per-client API rate limits (PRD FR-1.6; architecture.md §8, Redis db 1).

Every view sets `throttle_scope` ("notifications", "templates", "otp_send", "otp_verify") and
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] gives each scope a rate such as "600/min". A client
over its limit gets 429 rate_limited with Retry-After (DRF raises Throttled; the exception
handler keeps the header).

Fixed-window counter: one key per (scope, client, window), counted with INCR and expired with
the window, in one atomic round trip. DRF's own SimpleRateThrottle keeps a list of every
request time per client (memory grows with the rate) and reads then writes it (parallel
requests can slip past). The trade-off: up to twice the rate across a window boundary.

If Redis db 1 is down, requests are allowed and a WARNING is logged: a rate limiter must not
take the whole API down. After such a failure this process doesn't ask Redis at all for
REDIS_DOWN_PAUSE_SECONDS (apps/core/redis.py), so requests don't each wait for it; those
requests are allowed without a log line. The OTP endpoints answer 503 then anyway (their
store is Redis), and OTP brute force is also capped per challenge and per recipient
(apps/otp/store.py).
"""

import logging
import time

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from redis.exceptions import RedisError
from rest_framework.settings import api_settings
from rest_framework.throttling import BaseThrottle

from apps.core.redis import RedisPaused, cache_redis, guard

logger = logging.getLogger(__name__)

KEY_PREFIX = "throttle"
_PERIOD_SECONDS = {"s": 1, "m": 60, "h": 3600, "d": 86400}


def parse_rate(rate: str) -> tuple[int, int]:
    """'600/min' -> (600, 60). The period may be s, sec, m, min, h, hour, d or day.

    Raises ImproperlyConfigured for anything else, including a count below 1.
    """
    try:
        count, period = rate.split("/")
        limit, seconds = int(count), _PERIOD_SECONDS[period.strip()[0]]
    except (AttributeError, ValueError, KeyError, IndexError) as exc:
        raise ImproperlyConfigured(f"Invalid throttle rate {rate!r}; use e.g. '600/min'.") from exc
    if limit < 1:
        raise ImproperlyConfigured(f"Invalid throttle rate {rate!r}; the count must be >= 1.")
    return limit, seconds


def check_rates() -> None:
    """Refuse to start with a malformed rate (called by ClientsConfig.ready()). No I/O."""
    for rate in api_settings.DEFAULT_THROTTLE_RATES.values():
        parse_rate(rate)


class ClientRateThrottle(BaseThrottle):
    """Limits each API client per view scope. Views without a scope, and requests without an
    authenticated client (the open API docs), are not limited."""

    def __init__(self) -> None:
        self._wait: float | None = None

    def allow_request(self, request, view) -> bool:
        scope = getattr(view, "throttle_scope", None)
        client = request.auth
        if not scope or client is None:
            return True
        try:
            limit, period = parse_rate(api_settings.DEFAULT_THROTTLE_RATES[scope])
        except KeyError as exc:
            raise ImproperlyConfigured(f"No throttle rate for scope {scope!r}.") from exc

        now = time.time()
        window = int(now // period)
        key = f"{KEY_PREFIX}:{scope}:{client.pk}:{window}"
        try:
            with guard(settings.REDIS_CACHE_URL):
                with cache_redis().pipeline(transaction=True) as pipe:
                    # The key outlives its window by a second, so a late request can't
                    # restart it.
                    count, _ = pipe.incr(key).expire(key, period + 1, nx=True).execute()
        except RedisPaused:
            return True  # Redis was down a moment ago; the failure itself was logged below
        except RedisError as exc:
            logger.warning(
                "throttle_unavailable",
                extra={"scope": scope, "client_id": str(client.pk), "error": type(exc).__name__},
            )
            return True

        if count <= limit:
            return True
        self._wait = (window + 1) * period - now
        return False

    def wait(self) -> float | None:
        """Seconds until the current window ends (DRF rounds it up for Retry-After)."""
        return self._wait
