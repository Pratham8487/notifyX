"""FakeProvider: for tests, the Phase 2 isolation check and load tests. It sends nothing.

It remembers every message per notification, so a test can check that an email went out
exactly once. One instance lives per process (registry.get_provider()); the `fake_provider`
fixture resets it. FAKE_PROVIDER_LATENCY_MS makes each send take as long as a real provider's,
so a bulk backlog can build up. Failure injection (transient/permanent rates, timeouts) and
the Redis send counter for separate worker processes arrive in Phase 4 (architecture.md §13).
"""

import threading
import time
import uuid
from collections import defaultdict
from uuid import UUID

from django.conf import settings

from apps.providers.base import EmailMessage, SendResult


class FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self._lock = threading.Lock()  # an embedded Celery worker (Phase 2) sends from a thread
        self._sent: defaultdict[str, list[EmailMessage]] = defaultdict(list)

    def send(self, message: EmailMessage) -> SendResult:
        """Wait FAKE_PROVIDER_LATENCY_MS (read per send), record the message and accept it.

        No network. The wait happens outside the lock, so parallel sends overlap.
        """
        latency_ms = settings.FAKE_PROVIDER_LATENCY_MS
        if latency_ms > 0:
            time.sleep(latency_ms / 1000)
        with self._lock:
            self._sent[message.notification_id].append(message)
        return SendResult(provider=self.name, provider_message_id=f"fake-{uuid.uuid4()}")

    def messages_for(self, notification_id: UUID | str) -> list[EmailMessage]:
        with self._lock:
            return list(self._sent.get(str(notification_id), []))

    def sends_for(self, notification_id: UUID | str) -> int:
        return len(self.messages_for(notification_id))

    def reset(self) -> None:
        with self._lock:
            self._sent.clear()
