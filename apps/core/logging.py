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
import re

# Attributes every LogRecord has, plus the two that Formatter.format() adds.
STANDARD_ATTRS = frozenset(vars(logging.makeLogRecord({}))) | {"message", "asctime"}

REDACTED = "[redacted]"

# `extra` field names that may carry a secret: whole names, or the endings _token, _secret and
# _password. `error_code` and `otp_challenge_id` don't match and stay visible.
_SECRET_FIELD = re.compile(
    r"^(?:code|otp|otp_code|code_hash|context|authorization|api_key|raw_key)$"
    r"|(?:^|_)(?:token|secret|password)$"
)
# A string that looks like an OTP: exactly six digits.
_OTP_LIKE = re.compile(r"\d{6}")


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


def _looks_secret(name: str, value: object) -> bool:
    return bool(_SECRET_FIELD.search(name)) or (
        isinstance(value, str) and _OTP_LIKE.fullmatch(value) is not None
    )


class RedactSecretsFilter(logging.Filter):
    """Masks OTP-like and secret values before a line is printed (phases.md task 3.6).

    A safety net, not a permission (rules.md §8): call sites never log codes, keys or context.
    It masks `extra` fields whose name looks secret (code, otp, token, secret, password, ...)
    and any `extra` field or %-format argument that is a six-digit string. Attach it to a
    handler: filters on a parent logger don't see records from its child loggers. Interim
    until structlog's redaction processor (Phase 5).
    """

    def filter(self, record: logging.LogRecord) -> bool:
        for name, value in list(vars(record).items()):
            if name not in STANDARD_ATTRS and not name.startswith("_"):
                if _looks_secret(name, value):
                    setattr(record, name, REDACTED)
        if isinstance(record.args, tuple):
            record.args = tuple(REDACTED if _looks_secret("", arg) else arg for arg in record.args)
        return True
