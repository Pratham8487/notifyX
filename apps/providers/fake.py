"""FakeProvider: for tests (and load tests in Phase 6). It sends nothing.

It remembers every message per notification, so a test can check that an email went out
exactly once. One instance lives per process (registry.get_provider()); the `fake_provider`
fixture resets it. Fault injection (latency, transient/permanent rates, timeouts) and the Redis
send counter for separate worker processes arrive in Phase 4 (testing-strategy.md §11).
"""

import threading
import uuid
from collections import defaultdict
from uuid import UUID

from apps.providers.base import EmailMessage, SendResult


class FakeProvider:
    name = "fake"

    def __init__(self) -> None:
        self._lock = threading.Lock()  # an embedded Celery worker (Phase 2) sends from a thread
        self._sent: defaultdict[str, list[EmailMessage]] = defaultdict(list)

    def send(self, message: EmailMessage) -> SendResult:
        """Record the message and accept it. No network."""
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
