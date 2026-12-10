"""Structured logging with structlog (architecture.md §14; rules.md §8; PRD FR-8.2).

NotifyX logs facts: a snake_case event name plus IDs, e.g.

    logger.info("email_sent", extra={"notification_id": ..., "provider": ...})

Every line of the `apps.*` loggers goes through one processor chain, in the API and in the
workers, and is rendered as JSON (LOG_FORMAT=json, the production default) or as a readable
`key=value` line (LOG_FORMAT=console):

    {"event": "email_sent", "level": "info", "logger": "apps.notifications.services",
     "timestamp": "2026-12-10T11:05:00.123456Z", "request_id": ..., "notification_id": ...}

The chain adds the bound context (the request ID and client ID in the API; the task ID, task
name, notification ID and retry number in a worker), the level, the logger name and a UTC
timestamp, then redacts. Loggers created with logging.getLogger() and with
structlog.get_logger() both end up here, so existing call sites keep working.

Redaction is a safety net, not a permission (rules.md §8): call sites never log codes, keys,
context values or addresses. It masks fields whose name looks secret, any six-digit string (an
OTP) and every email address, in field values and in the event text.
"""

import logging
import os
import re
import sys
from typing import Any

import structlog
from structlog.contextvars import bind_contextvars, clear_contextvars

REDACTED = "[redacted]"

# Field names that may carry a secret: whole names, or the endings _token, _secret, _password
# and _key. `error_code`, `otp_challenge_id` and `idempotency_key` are named here as safe.
_SECRET_FIELD = re.compile(
    r"^(?:code|otp|otp_code|code_hash|context|authorization|api_key|raw_key|key_hash|password"
    r"|html|text|body|subject|raw_payload)$"
    r"|(?:^|_)(?:token|secret|password|key)$"
)
_SAFE_FIELDS = frozenset({"idempotency_key"})
# A value that is exactly six digits looks like an OTP; so does a six-digit word in the event
# text. Digits inside a longer token (a UUID, a timestamp) are not touched.
_OTP_VALUE = re.compile(r"\d{6}")
_OTP_WORD = re.compile(r"\b\d{6}\b")
# An email address: the local part is cut to its first character, the domain stays.
_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
# How deep nested dicts and lists are cleaned; anything deeper is dropped.
_MAX_DEPTH = 4

LOG_FORMATS = ("console", "json")


def mask_email(text: str) -> str:
    """'john.doe@example.com' -> 'j***@example.com', anywhere in `text`."""
    return _EMAIL.sub(r"\1***@\2", text)


def _clean(value: Any, depth: int = 0) -> Any:
    """Mask OTP-like strings and email addresses in a value, whatever its shape. Numbers stay:
    a code is always a string, and a count or a duration may have six digits."""
    if isinstance(value, str):
        return REDACTED if _OTP_VALUE.fullmatch(value) else mask_email(value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if depth >= _MAX_DEPTH:
        return REDACTED
    if isinstance(value, dict):
        return {str(key): _clean_field(str(key), item, depth + 1) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_clean(item, depth + 1) for item in value]
    return _clean(str(value), depth)  # UUIDs, enums, exceptions: by their text


def _clean_field(name: str, value: Any, depth: int = 0) -> Any:
    if name not in _SAFE_FIELDS and _SECRET_FIELD.search(name):
        return REDACTED
    return _clean(value, depth)


def redact(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    """structlog processor: mask secrets, OTP-like numbers and email addresses.

    Runs on every field and on the event text. `exc_info` is left for the renderer; structlog's
    own keys (starting with an underscore) are left alone.
    """
    for name, value in list(event_dict.items()):
        if name.startswith("_") or name == "exc_info":
            continue
        if name == "event":
            event_dict[name] = mask_email(_OTP_WORD.sub(REDACTED, str(value)))
        else:
            event_dict[name] = _clean_field(name, value)
    return event_dict


def _shared_processors() -> list:
    """What happens to every record before it is rendered, in order."""
    return [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.ExtraAdder(),  # the `extra` fields of logging.getLogger() call sites
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        redact,
    ]


def build_formatter(log_format: str = "console") -> logging.Formatter:
    """The formatter of the console handler (config/settings/base.py, LOGGING).

    `json`: one JSON object per line, with a traceback as a string field. `console`: a
    readable line, colored only on a terminal that supports it.
    """
    if log_format not in LOG_FORMATS:
        raise ValueError(f"LOG_FORMAT must be one of {', '.join(LOG_FORMATS)}; got {log_format!r}.")
    if log_format == "json":
        final = [
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(sort_keys=False, default=str),
        ]
    else:
        colors = sys.stderr.isatty() and os.name != "nt"
        final = [structlog.dev.ConsoleRenderer(colors=colors)]
    return structlog.stdlib.ProcessorFormatter(
        foreign_pre_chain=_shared_processors(),
        processors=[structlog.stdlib.ProcessorFormatter.remove_processors_meta, *final],
    )


def configure_structlog() -> None:
    """Route structlog.get_logger() through the standard library, so it shares the handler,
    the level and the formatter above. Called once per process by CoreConfig.ready()."""
    structlog.configure(
        processors=[
            structlog.stdlib.filter_by_level,
            *_shared_processors(),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


# Context binding. The values are plain IDs; they appear on every line logged while bound.


def bind_request(request_id: str) -> None:
    """Start a request's log context (RequestIDMiddleware)."""
    clear_contextvars()
    bind_contextvars(request_id=request_id)


def bind_client(client_id: Any) -> None:
    """Add the authenticated client to the request's log context."""
    bind_contextvars(client_id=str(client_id))


def clear_context() -> None:
    clear_contextvars()


def bind_task(task_id: str, task: Any, args: tuple | list | None, **_signal: Any) -> None:
    """Celery task_prerun: every line a task logs carries its ID, name, queue and retry number,
    and the notification ID when the task has one (its only argument)."""
    clear_contextvars()
    request = task.request
    context = {
        "task_id": task_id,
        "task": task.name,
        "queue": (request.delivery_info or {}).get("routing_key"),
        "task_retries": request.retries,
    }
    if args and isinstance(args[0], str):
        context["notification_id"] = args[0]
    bind_contextvars(**{key: value for key, value in context.items() if value is not None})


def unbind_task(**_signal: Any) -> None:
    """Celery task_postrun: a pool process is reused, so nothing may leak into the next task."""
    clear_contextvars()
