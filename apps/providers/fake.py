"""FakeProvider: for tests, the isolation check, the reliability checks and load tests. It
sends nothing.

It remembers every accepted send per notification, so a check can tell that an email went out
exactly once, or count the duplicates. In memory by default (one instance per process,
registry.get_provider(); the `fake_provider` fixture resets it). With
FAKE_PROVIDER_RECORD_IN_REDIS it counts in Redis db 1 instead (hash `fake:sends`), so sends
from several worker processes and containers add up.

FAKE_PROVIDER_LATENCY_MS makes each send take as long as a real provider's. Fault injection
(phases.md task 4.6), all read per send:

    FAKE_PROVIDER_TRANSIENT_RATE   share of sends that fail with a transient error (retried)
    FAKE_PROVIDER_PERMANENT_RATE   share of sends that fail with a permanent error
    FAKE_PROVIDER_MODE=timeout     every send times out; nothing is accepted
    FAKE_PROVIDER_MODE=accept_then_timeout
                                   a notification's first send is accepted and then reported
                                   as a timeout, so the retry sends the email a second time:
                                   the duplicate that at-least-once delivery cannot avoid
"""

import random
import threading
import time
import uuid
from collections import defaultdict
from uuid import UUID

import redis
from django.conf import settings

from apps.core.redis import cache_redis
from apps.providers.base import (
    EmailMessage,
    PermanentProviderError,
    SendResult,
    TransientProviderError,
)

# Redis db 1: notification ID -> number of accepted sends.
SENDS_KEY = "fake:sends"


class FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self._lock = threading.Lock()  # an embedded Celery worker sends from a thread
        self._sent: defaultdict[str, list[EmailMessage]] = defaultdict(list)

    def send(self, message: EmailMessage) -> SendResult:
        """Wait FAKE_PROVIDER_LATENCY_MS, maybe fail as configured, else record and accept.

        No network, except the Redis counter when FAKE_PROVIDER_RECORD_IN_REDIS is on. The wait
        happens outside the lock, so parallel sends overlap. Raises TransientProviderError or
        PermanentProviderError for an injected fault.
        """
        latency_ms = settings.FAKE_PROVIDER_LATENCY_MS
        if latency_ms > 0:
            time.sleep(latency_ms / 1000)

        mode = settings.FAKE_PROVIDER_MODE
        if mode == "timeout":
            raise _timeout()
        # Simulated faults, not security: the plain random module is right here.
        draw = random.random()  # noqa: S311
        if draw < settings.FAKE_PROVIDER_PERMANENT_RATE:
            raise PermanentProviderError(
                "The fake provider rejected the email.", code="fake_permanent_error"
            )
        if draw < settings.FAKE_PROVIDER_PERMANENT_RATE + settings.FAKE_PROVIDER_TRANSIENT_RATE:
            raise TransientProviderError(
                "The fake provider failed temporarily.", code="fake_transient_error"
            )

        sends = self._record(message)
        if mode == "accept_then_timeout" and sends == 1:
            raise _timeout()  # the email "went out", but the caller never learns it
        return SendResult(provider=self.name, provider_message_id=f"fake-{uuid.uuid4()}")

    def _record(self, message: EmailMessage) -> int:
        """Count the accepted send; returns how many this notification has now."""
        if settings.FAKE_PROVIDER_RECORD_IN_REDIS:
            try:
                return int(cache_redis().hincrby(SENDS_KEY, message.notification_id, 1))
            except redis.RedisError as exc:
                # An uncounted send would hide a duplicate, so the send fails instead.
                raise TransientProviderError(
                    "The fake provider could not count the send.", code="fake_record_failed"
                ) from exc
        with self._lock:
            self._sent[message.notification_id].append(message)
            return len(self._sent[message.notification_id])

    def messages_for(self, notification_id: UUID | str) -> list[EmailMessage]:
        """The messages accepted for one notification (in-memory recording only)."""
        with self._lock:
            return list(self._sent.get(str(notification_id), []))

    def sends_for(self, notification_id: UUID | str) -> int:
        """Accepted sends for one notification, from memory or from Redis."""
        if settings.FAKE_PROVIDER_RECORD_IN_REDIS:
            return int(cache_redis().hget(SENDS_KEY, str(notification_id)) or 0)
        return len(self.messages_for(notification_id))

    def reset(self) -> None:
        """Forget every recorded send (memory, and the Redis counter if it is in use)."""
        with self._lock:
            self._sent.clear()
        if settings.FAKE_PROVIDER_RECORD_IN_REDIS:
            cache_redis().delete(SENDS_KEY)


def _timeout() -> TransientProviderError:
    return TransientProviderError("The fake provider did not answer in time.", code="fake_timeout")
