"""Notifications: create, send, and change status (architecture.md §5.1, §6; PRD FR-2).

Every status change goes through transition() (rules.md golden rule 5). In Phase 1 the API
sends synchronously with send_now(); from Phase 2 deliver() runs as the Celery task body.
"""

import logging
import time
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models import F
from django.db.models.functions import Now

from apps.clients.models import APIClient
from apps.core.exceptions import InvalidTransition, NotFound, TemplateError
from apps.core.validators import validate_recipient
from apps.email_templates import services as template_services
from apps.email_templates.rendering import render_email
from apps.notifications.enums import TRANSITIONS, Kind, Priority, Status
from apps.notifications.models import Notification
from apps.providers.base import EmailMessage, ProviderError
from apps.providers.registry import get_provider

logger = logging.getLogger(__name__)

# The lifecycle timestamp each status writes (delivered_at arrives in Phase 5).
TIMESTAMP_FIELDS: dict[Status, str] = {
    Status.QUEUED: "queued_at",
    Status.PROCESSING: "processing_started_at",
    Status.SENT: "sent_at",
    Status.FAILED: "failed_at",
}


def create_notification(
    api_client: APIClient,
    *,
    recipient: str,
    template_name: str,
    context: dict[str, Any] | None = None,
    priority: str = Priority.NORMAL,
) -> Notification:
    """Validate, test-render and store a new PENDING notification for `api_client`.

    The client's latest active version of `template_name` is pinned on the row. The render
    only proves that the context is complete and safe; the email is rendered again from the
    pinned version when it is sent.

    Side effect: one INSERT. Raises ValidationError (on "recipient") or TemplateError
    (unknown template, undefined variable, sandbox violation); nothing is stored then.
    Never logs the recipient or the context.
    """
    context = {} if context is None else context
    try:
        recipient = validate_recipient(recipient)
    except ValidationError as exc:
        raise ValidationError({"recipient": exc.messages}) from exc
    try:
        template = template_services.resolve(api_client, template_name)
    except NotFound as exc:
        raise TemplateError(
            f"Template '{template_name}' was not found.",
            details={"template": [f"Unknown template: {template_name}"]},
        ) from exc
    render_email(template, context)

    notification = Notification.objects.create(
        api_client=api_client,
        template=template,
        kind=Kind.STANDARD,
        priority=Priority(priority),
        recipient=recipient,
        context=context,
    )
    logger.info(
        "notification_created",
        extra={
            "notification_id": str(notification.id),
            "client_id": str(api_client.id),
            "template_name": template.name,
            "template_version": template.version,
        },
    )
    return notification


def transition(
    notification_id: UUID | str,
    to: Status | str,
    *,
    allowed_from: Iterable[Status | str],
    **fields: Any,
) -> bool:
    """Move a notification to `to`, but only if its status is still one of `allowed_from`.

    One conditional `UPDATE ... WHERE id = %s AND status IN (allowed_from)`. PostgreSQL
    re-checks the status itself, so when callers race, exactly one wins. The UPDATE writes
    the status, the lifecycle timestamp for `to` and `updated_at` (both from the database
    clock), plus `fields`, e.g. `provider_message_id=...` or `attempt_count=F(...) + 1`.

    Returns True if the row changed. False means it was already handled, is out of order or
    doesn't exist; callers treat that as a no-op.

    Raises, before touching the database: InvalidTransition if the state machine forbids
    any `allowed_from` -> `to` (a bug in the caller); ValueError for an unknown status;
    TypeError if `fields` tries to set the status or the timestamp this call writes.
    """
    target = Status(to)
    sources = {Status(source) for source in allowed_from}
    forbidden = sorted(source for source in sources if target not in TRANSITIONS[source])
    if not sources or forbidden:
        raise InvalidTransition(
            f"{target} cannot be reached from {', '.join(forbidden) or 'no status'}."
        )

    stamp = TIMESTAMP_FIELDS.get(target)
    reserved = {"status", stamp} & fields.keys()
    if reserved:
        raise TypeError(f"transition() sets {', '.join(sorted(reserved))} itself.")

    updates: dict[str, Any] = {**fields, "status": target, "updated_at": Now()}
    if stamp:
        updates[stamp] = Now()
    changed = Notification.objects.filter(pk=notification_id, status__in=sources).update(**updates)
    return changed == 1


def send_now(notification_id: UUID | str) -> None:
    """Phase 1 only: queue a PENDING notification and deliver it within the request.

    Stands in for the outbox publish of Phase 2, which moves PENDING -> QUEUED and hands
    deliver() to a Celery worker. Side effects: one conditional UPDATE, then all of
    deliver()'s. A notification that is not PENDING is left alone.
    """
    if transition(notification_id, Status.QUEUED, allowed_from=[Status.PENDING]):
        deliver(notification_id)


def deliver(notification_id: UUID | str) -> None:
    """Render and send one QUEUED notification, then mark it SENT or FAILED.

    Idempotent (rules.md golden rule 6): it first claims the row, QUEUED -> PROCESSING with
    attempt_count + 1. A row that isn't QUEUED (already handled, or unknown) is left alone.

    Side effects: conditional UPDATEs on the row, never inside a transaction (rules.md §5);
    one provider.send(), a network call for SMTP; logs with IDs, the provider and the error
    code only. In Phase 1 every failure is final and stored as last_error_code: a provider
    error keeps its code, a template that no longer renders is "template_error", anything
    else is "unhandled_error" (logged with its traceback). Phase 4 retries transient errors.
    A failed send never raises; database errors do.
    """
    claimed = transition(
        notification_id,
        Status.PROCESSING,
        allowed_from=[Status.QUEUED],
        attempt_count=F("attempt_count") + 1,
    )
    if not claimed:
        logger.info("delivery_skipped", extra={"notification_id": str(notification_id)})
        return

    log = {"notification_id": str(notification_id), "provider": settings.EMAIL_PROVIDER}
    try:
        provider = get_provider()
        message = _build_message(notification_id)
        started = time.monotonic()
        result = provider.send(message)
        duration_ms = round((time.monotonic() - started) * 1000)
    except (TemplateError, ProviderError) as exc:
        _record_failure(notification_id, exc.code, log)
    except Exception:  # a bug: fail the row rather than leave it PROCESSING (rules.md §7.3)
        _record_failure(notification_id, "unhandled_error", log, exc_info=True)
    else:
        _record_result(
            notification_id,
            Status.SENT,
            log,
            provider_message_id=result.provider_message_id,
            last_error_code="",
        )
        logger.info("email_sent", extra={**log, "duration_ms": duration_ms})


def _build_message(notification_id: UUID | str) -> EmailMessage:
    """Render the notification's pinned template version. Raises TemplateError."""
    notification = Notification.objects.select_related("api_client", "template").get(
        pk=notification_id
    )
    rendered = render_email(notification.template, notification.context)
    return EmailMessage(
        notification_id=str(notification.id),
        to=notification.recipient,
        from_email=notification.api_client.from_email or settings.DEFAULT_FROM_EMAIL,
        subject=rendered.subject,
        html=rendered.html,
        text=rendered.text,
    )


def _record_failure(
    notification_id: UUID | str, code: str, log: dict[str, str], *, exc_info: bool = False
) -> None:
    _record_result(notification_id, Status.FAILED, log, last_error_code=code)
    logger.error("email_send_failed", extra={**log, "error_code": code}, exc_info=exc_info)


def _record_result(
    notification_id: UUID | str, to: Status, log: dict[str, str], **fields: Any
) -> None:
    """PROCESSING -> `to`. If something else moved the row meanwhile, leave it and warn."""
    if not transition(notification_id, to, allowed_from=[Status.PROCESSING], **fields):
        logger.warning("delivery_result_not_recorded", extra={**log, "target_status": to})
