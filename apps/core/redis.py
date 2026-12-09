"""Redis clients, one per logical database (architecture.md §8; rules.md §3.1).

    otp_redis()     db 2: OTP challenges, delivery copies, send limits (apps/otp/store.py)
    cache_redis()   db 1: per-client API rate limits (apps/clients/throttles.py)

The broker (db 0) belongs to Celery. Every client here:
- bounds each call with REDIS_SOCKET_TIMEOUT_SECONDS (rules.md §7.4);
- retries only connection errors, REDIS_RETRY_ATTEMPTS times with a short backoff. A timeout
  is never retried, because the command may already have run (OTP scripts count attempts);
- decodes replies to str.

One client per URL and process: redis-py clients are thread-safe and pool their connections,
and the pool reconnects by itself in a forked Celery worker. No call here touches the network;
the first command opens a connection.
"""

from functools import cache

import redis
from django.conf import settings
from redis.backoff import ExponentialWithJitterBackoff
from redis.retry import Retry

# Backoff between connection retries: 10 ms, growing, capped at 100 ms.
_BACKOFF_BASE_SECONDS = 0.01
_BACKOFF_CAP_SECONDS = 0.1
# Close and replace a pooled connection that has been idle this long before using it.
_HEALTH_CHECK_INTERVAL_SECONDS = 30


def otp_redis() -> redis.Redis:
    """The OTP store, Redis db 2 (REDIS_OTP_URL)."""
    return client_for(settings.REDIS_OTP_URL)


def cache_redis() -> redis.Redis:
    """The cache database, Redis db 1 (REDIS_CACHE_URL)."""
    return client_for(settings.REDIS_CACHE_URL)


@cache
def client_for(url: str) -> redis.Redis:
    """The process-wide client for `url`. Settings are read once per URL."""
    timeout = settings.REDIS_SOCKET_TIMEOUT_SECONDS
    return redis.Redis.from_url(
        url,
        decode_responses=True,
        socket_connect_timeout=timeout,
        socket_timeout=timeout,
        health_check_interval=_HEALTH_CHECK_INTERVAL_SECONDS,
        retry=Retry(
            ExponentialWithJitterBackoff(base=_BACKOFF_BASE_SECONDS, cap=_BACKOFF_CAP_SECONDS),
            settings.REDIS_RETRY_ATTEMPTS,
            supported_errors=(redis.ConnectionError,),
        ),
    )
