"""ConsoleProvider: development only. Prints the email instead of sending it.

The output is the exact MIME message SMTPProvider would send. It goes to a stream (stdout by
default), never through logging, because rules.md §8 forbids logging email bodies. In a Celery
worker too: CELERY_WORKER_REDIRECT_STDOUTS is off, so stdout stays stdout.
Production settings refuse this provider.
"""

import sys
import threading
from typing import TextIO

from apps.providers.base import EmailMessage, SendResult
from apps.providers.smtp import build_email, new_message_id

SEPARATOR = "-" * 79


class ConsoleProvider:
    name = "console"

    def __init__(self, stream: TextIO | None = None) -> None:
        self._stream = stream  # None: sys.stdout at send time
        self._lock = threading.Lock()

    def send(self, message: EmailMessage) -> SendResult:
        """Write the whole email to the stream. No network."""
        message_id = new_message_id(message.from_email)
        mime = build_email(message, message_id=message_id).message()
        stream = self._stream or sys.stdout
        with self._lock:
            stream.write(f"{mime.as_string()}\n{SEPARATOR}\n")
            stream.flush()
        return SendResult(provider=self.name, provider_message_id=message_id)
