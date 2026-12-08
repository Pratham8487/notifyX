"""Interim log format: the message, then every `extra` field as key=value.

NotifyX logs facts with IDs in `extra`, e.g.
    logger.info("email_sent", extra={"notification_id": ..., "provider": ...})
The standard formatter drops those fields, so this one appends them:
    ... INFO apps.notifications.services email_sent notification_id=... provider=fake

config/settings/base.py attaches it to the `apps` loggers only. Phase 5 replaces it with
structlog and a redaction processor (architecture.md §14). It prints whatever a call site puts
in `extra`, so call sites keep following rules.md §8: IDs and codes, never personal data.
"""

import logging

# Attributes every LogRecord has, plus the two that Formatter.format() adds.
STANDARD_ATTRS = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


def _safe(value: object) -> str:
    """One line per record: escape line breaks, so a value can't forge another log line."""
    return str(value).replace("\r", "\\r").replace("\n", "\\n")


class KeyValueFormatter(logging.Formatter):
    def formatMessage(self, record: logging.LogRecord) -> str:
        """The usual line, then the extras in the order the call site gave them.

        Runs before Formatter.format() adds a traceback, so the extras stay on the first line.
        Doesn't change the record (other handlers, such as pytest's caplog, see it unchanged).
        """
        line = super().formatMessage(record)
        extras = " ".join(
            f"{key}={_safe(value)}"
            for key, value in vars(record).items()
            if key not in STANDARD_ATTRS and not key.startswith("_")
        )
        return f"{line} {extras}" if extras else line
