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

The pause while Redis is down. The socket timeouts don't bound everything: when the server's
name stops resolving (a stopped container, a removed DNS record) each connection attempt
waited about 4 s in the lookup, and a request makes several (measured 2026-12-15:
POST /notifications/ took 16 to 26 s). So after a connection failure this process leaves that
Redis server alone for REDIS_DOWN_PAUSE_SECONDS:

    guard(url)      wraps a Redis call: raises RedisPaused at once during the pause, starts
                    the pause on a connection error or timeout
    may_use(url)    the same question without a call to wrap (the outbox fast path)
    mark_down(url), mark_up(url)

The pause is a point in time, never a flag. When it has passed, a background thread asks the
server with one PING (never a request: a request that tried would wait for the lookup again,
12 s measured) and the pause is renewed meanwhile. A PING that is answered ends the pause; one
that fails changes nothing, and the next check starts when the renewed pause has passed. So a
server that is back is found within about one pause, and a server that stays down costs one
slow request per process: the one that found it down. The state is per process and per server
(host and port): the three databases share it. REDIS_DOWN_PAUSE_SECONDS = 0 turns it all off.
"""

import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from urllib.parse import urlsplit

import redis
from django.conf import settings
from redis.backoff import ExponentialWithJitterBackoff
from redis.retry import Retry

# Backoff between connection retries: 10 ms, growing, capped at 100 ms.
_BACKOFF_BASE_SECONDS = 0.01
_BACKOFF_CAP_SECONDS = 0.1
# Close and replace a pooled connection that has been idle this long before using it.
_HEALTH_CHECK_INTERVAL_SECONDS = 30

# (host, port) -> time.monotonic() until which this process does not try that server.
_paused_until: dict[tuple[str, int], float] = {}
# (host, port) -> the URL whose call failed; the background check pings that one.
_down_urls: dict[tuple[str, int], str] = {}
# Servers a background check is running for right now: never two at once per server.
_checking: set[tuple[str, int]] = set()
_pause_lock = threading.Lock()


class RedisPaused(redis.ConnectionError):
    """Not tried: an earlier call found this Redis server down a moment ago. A
    redis.ConnectionError, so code that already handles Redis being down handles it too."""


def may_use(url: str) -> bool:
    """False while `url`'s server is paused. Never waits and never touches the network: when
    the pause has passed it is renewed and a background thread checks the server."""
    server = _server(url)
    if server not in _paused_until:
        return True
    with _pause_lock:
        until = _paused_until.get(server)
        if until is None:
            return True
        now = time.monotonic()
        if now < until:
            return False
        _paused_until[server] = now + settings.REDIS_DOWN_PAUSE_SECONDS
        start_check = server not in _checking
        if start_check:
            _checking.add(server)
    if start_check:
        _start_check(server)
    return False


def mark_down(url: str) -> None:
    """A call to `url`'s server failed to connect or timed out: start the pause."""
    pause = settings.REDIS_DOWN_PAUSE_SECONDS
    if pause <= 0:
        return
    server = _server(url)
    with _pause_lock:
        _paused_until[server] = time.monotonic() + pause
        _down_urls[server] = url


def mark_up(url: str) -> None:
    """A call to `url`'s server worked: end the pause, if there was one."""
    server = _server(url)
    if server in _paused_until:
        with _pause_lock:
            _paused_until.pop(server, None)
            _down_urls.pop(server, None)


def _start_check(server: tuple[str, int]) -> None:
    threading.Thread(target=_check, args=(server,), name="redis-down-check", daemon=True).start()


def _check(server: tuple[str, int]) -> None:
    """Ask a paused server whether it is back; end the pause if it answers. Runs in its own
    thread because the attempt itself can take long (the name lookup has no timeout)."""
    try:
        url = _down_urls.get(server)
        if url is not None and _answers(url):
            mark_up(url)
    finally:
        with _pause_lock:
            _checking.discard(server)


def _answers(url: str) -> bool:
    """One PING on a connection of its own, not from the pool the requests use. What guard()
    treats as "down" is "no answer" here too: redis-py's ConnectionError (which includes a
    refused login and a server that is still loading its data) and TimeoutError. Any other
    error reply is an answer: the server is there, and the real call will say what is wrong."""
    timeout = settings.REDIS_SOCKET_TIMEOUT_SECONDS
    client = redis.Redis.from_url(url, socket_connect_timeout=timeout, socket_timeout=timeout)
    try:
        client.ping()
    except redis.ConnectionError, redis.TimeoutError:
        return False
    except redis.RedisError:
        return True
    finally:
        client.close()
    return True


@contextmanager
def guard(url: str) -> Iterator[None]:
    """Wrap one Redis call (or one pipeline) to `url`.

    Raises RedisPaused without touching the network during the pause. A redis.ConnectionError
    or redis.TimeoutError from the call starts the pause and is raised on; any other error
    (a script error, a wrong type) says nothing about the server and changes nothing.
    """
    if not may_use(url):
        raise RedisPaused("Redis was unreachable a moment ago; not trying yet.")
    try:
        yield
    except redis.ConnectionError, redis.TimeoutError:
        mark_down(url)
        raise
    mark_up(url)


def _server(url: str) -> tuple[str, int]:
    parts = urlsplit(url)
    return parts.hostname or "localhost", parts.port or 6379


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
