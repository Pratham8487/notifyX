"""Plain helpers shared by tests (not fixtures).

wait_for_status() (Phase 2) and the secrecy-scan helpers (Phase 3) are added in their phases.
"""

import uuid
from pathlib import Path

import redis

from apps.providers.base import EmailMessage

TESTS_DIR = Path(__file__).resolve().parent

# Tests may only use Redis logical databases from 10 up; 0-2 belong to development.
MIN_TEST_REDIS_DB = 10


def layer_of(path: Path | str) -> str | None:
    """Return the test layer of a path: the first folder under tests/, or None."""
    try:
        relative = Path(path).resolve().relative_to(TESTS_DIR)
    except ValueError:
        return None
    return relative.parts[0] if len(relative.parts) > 1 else None


def assert_test_redis_db(url: str) -> int:
    """Return the logical database number in a Redis URL; refuse anything below 10.

    Parses the URL only; no connection is made.
    """
    db = int(redis.Redis.from_url(url).connection_pool.connection_kwargs.get("db", 0))
    if db < MIN_TEST_REDIS_DB:
        raise RuntimeError(
            f"Refusing to use non-test Redis db {db}; tests use databases {MIN_TEST_REDIS_DB}+."
        )
    return db


def flush_test_redis(*urls: str) -> None:
    """Flush the given test Redis databases.

    Every URL is checked first, so nothing is flushed if any of them is unsafe.
    Side effect: FLUSHDB on each database (needs a running Redis).
    """
    for url in urls:
        assert_test_redis_db(url)
    for url in urls:
        with redis.Redis.from_url(url, socket_connect_timeout=2, socket_timeout=2) as client:
            client.flushdb()


def make_email_message(**changes) -> EmailMessage:
    """A provider EmailMessage with harmless example values; pass fields to change them."""
    fields = {
        "notification_id": str(uuid.uuid4()),
        "to": "user@example.com",
        "from_email": "shop@example.com",
        "subject": "Your order ORD-1001",
        "html": "<p>Hi John</p>",
        "text": "Hi John",
        **changes,
    }
    return EmailMessage(**fields)
