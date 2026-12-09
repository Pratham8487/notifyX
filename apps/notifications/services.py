"""Notifications: create, queue, send, and change status (architecture.md §5.1, §6; PRD FR-2).

Every status change goes through transition() (rules.md golden rule 5). The API stores a
notification and publishes it after the commit (publish()); a Celery worker then runs deliver()
(tasks.py). The API never calls the email provider (rules.md golden rule 3).
"""

import logging
import time
from collections.abc import Callable, Iterable
from datetime import datetime
from functools import partial
from typing import Any
from uuid import UUID

from celery import current_app
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.db.models.functions import Now
from kombu.exceptions import OperationalError as BrokerError

from apps.clients.models import APIClient
from apps.core.exceptions import InvalidTransition, NotFound, ServiceUnavailable, TemplateError
from apps.core.validators import validate_recipient
from apps.email_templates import services as template_services
from apps.email_templates.models import EmailTemplate
from apps.email_templates.rendering import render_email
from apps.notifications import routing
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


class DeliveryCancelled(Exception):
    """Raised while preparing an email that must not go out any more (an expired OTP).

    deliver() then moves the row PROCESSING -> CANCELLED with `code` as its last_error_code.
    """

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


# deliver() hooks: values added to the stored context only in memory, and a step that runs once
# the provider has accepted the email. The OTP service passes both (apps/otp/services.py).
ExtraContext = Callable[[Notification], dict[str, Any]]
AfterSend = Callable[[Notification], None]


def create_notification(
    api_client: APIClient,
    *,
    recipient: str,
    template_name: str,
    context: dict[str, Any] | None = None,
    priority: str = Priority.NORMAL,
) -> Notification:
    """Validate, test-render and store a new PENDING notification, then queue it after commit.

    The client's latest active version of `template_name` is pinned on the row. The render
    only proves that the context is complete and safe; the email is rendered again from the
    pinned version when it is sent.

    Side effects: one INSERT, and publish() registered with transaction.on_commit. Outside a
    transaction (the API) it runs at once, so the row is QUEUED when this returns; inside one
    it runs only if that transaction commits. Raises ValidationError (on "recipient") or
    TemplateError (unknown template, undefined variable, sandbox violation); nothing is stored
    then. Never logs the recipient or the context.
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
    # Only plain values reach the callback, never the model instance.
    transaction.on_commit(
        partial(publish, notification.id, kind=notification.kind, priority=notification.priority)
    )
    return notification


def create_otp_notification(
    api_client: APIClient,
    *,
    notification_id: UUID,
    recipient: str,
    template: EmailTemplate,
    context: dict[str, Any],
    challenge_id: UUID,
    expires_at: datetime,
) -> Notification:
    """Store the email that delivers an OTP challenge, then queue it on `otp` after commit.

    Called by apps.otp.services.send_otp(), which has validated the recipient, test-rendered
    `template` and created the challenge in Redis under `notification_id`. `context` holds
    only non-secret values: the code never reaches PostgreSQL (FR-4.2); the worker adds it from
    the encrypted delivery copy.

    Side effects: one INSERT, publish() registered with transaction.on_commit (see
    create_notification), a log line with IDs only.
    """
    notification = Notification.objects.create(
        id=notification_id,
        api_client=api_client,
        template=template,
        kind=Kind.OTP,
        recipient=recipient,
        context=context,
        otp_challenge_id=challenge_id,
        expires_at=expires_at,
    )
    logger.info(
        "notification_created",
        extra={
            "notification_id": str(notification.id),
            "client_id": str(api_client.id),
            "kind": Kind.OTP,
            "otp_challenge_id": str(challenge_id),
            "template_name": template.name,
            "template_version": template.version,
        },
    )
    transaction.on_commit(
        partial(publish, notification.id, kind=notification.kind, priority=notification.priority)
    )
    return notification


def cancel(notification_id: UUID | str, *, reason: str) -> bool:
    """Cancel a notification that no worker has started: PENDING/QUEUED -> CANCELLED.

    `reason` is stored as last_error_code (short, no personal data), e.g. "otp_superseded".
    Returns False if the row had already moved on (a worker cancels a superseded OTP itself).
    Side effect: one conditional UPDATE.
    """
    cancelled = transition(
        notification_id,
        Status.CANCELLED,
        allowed_from=[Status.PENDING, Status.QUEUED],
        last_error_code=reason,
    )
    if cancelled:
        logger.info(
            "notification_cancelled",
            extra={"notification_id": str(notification_id), "reason": reason},
        )
    return cancelled


def publish(notification_id: UUID | str, *, kind: str, priority: str) -> bool:
    """Queue a PENDING notification: PENDING -> QUEUED, then send its task to the broker.

    Runs from transaction.on_commit, so a worker can read the committed row. The status changes
    first: a worker that takes the task at once already finds the row QUEUED (publishing first
    would let it see PENDING, skip the row and leave it QUEUED for good). The task carries the
    ID only. The queue follows the kind, never client input (PRD FR-5.3); a standard email's
    priority orders it inside the bulk queue (FR-2.7).

    Returns True when the task was sent. False when the row wasn't PENDING (nothing is sent),
    or when the broker refused the message: then a WARNING is logged and the row stays QUEUED
    without a task, the known gap the Phase 4 outbox closes. Never raises a broker error
    (rules.md §7.4). Side effects: one conditional UPDATE, one broker publish (network), logs
    with IDs only.
    """
    if not transition(notification_id, Status.QUEUED, allowed_from=[Status.PENDING]):
        return False
    task_name = routing.TASK_FOR_KIND[kind]
    options = {"priority": routing.BROKER_PRIORITY[priority]} if kind == Kind.STANDARD else {}
    log = {"notification_id": str(notification_id), "task": task_name}
    try:
        current_app.send_task(task_name, args=[str(notification_id)], **options)
    except BrokerError as exc:
        logger.warning("notification_publish_failed", extra={**log, "error": type(exc).__name__})
        return False
    logger.info("notification_queued", extra=log)
    return True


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


def deliver(
    notification_id: UUID | str,
    *,
    extra_context: ExtraContext | None = None,
    after_send: AfterSend | None = None,
) -> None:
    """Render and send one QUEUED notification, then mark it SENT, FAILED or CANCELLED.

    The body of the Celery tasks (tasks.py). Idempotent (rules.md golden rule 6): it first
    claims the row, QUEUED -> PROCESSING with attempt_count + 1, so a duplicate task or a row
    that isn't QUEUED (already handled, or unknown) is left alone.

    Optional hooks, used for OTP emails (apps/otp/services.py): `extra_context(notification)`
    returns values merged into the stored context in memory only (the code), or raises
    DeliveryCancelled, which ends the row CANCELLED without a send. `after_send(notification)`
    runs once the provider has accepted the email; if it fails, that is logged and the row is
    still SENT. Standard emails pass neither.

    Side effects: conditional UPDATEs on the row, never inside a transaction (rules.md §5);
    one provider.send(), a network call for SMTP; the hooks' own; logs with IDs, the provider
    and the error code only. Until Phase 4 every failure is final and stored as
    last_error_code: a provider error keeps its code, a template that no longer renders is
    "template_error", a dependency that is down is "service_unavailable", anything else is
    "unhandled_error" (logged with its traceback). Phase 4 retries transient errors. A failed
    send never raises; database errors do.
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
        notification = Notification.objects.select_related("api_client", "template").get(
            pk=notification_id
        )
        context = notification.context
        if extra_context is not None:
            context = {**context, **extra_context(notification)}
        message = _build_message(notification, context)
        started = time.monotonic()
        result = provider.send(message)
        duration_ms = round((time.monotonic() - started) * 1000)
    except DeliveryCancelled as exc:
        _record_result(notification_id, Status.CANCELLED, log, last_error_code=exc.code)
        logger.info("delivery_cancelled", extra={**log, "reason": exc.code})
    except (TemplateError, ProviderError, ServiceUnavailable) as exc:
        _record_failure(notification_id, exc.code, log)
    except Exception:  # a bug: fail the row rather than leave it PROCESSING (rules.md §7.3)
        _record_failure(notification_id, "unhandled_error", log, exc_info=True)
    else:
        if after_send is not None:
            _run_after_send(after_send, notification, log)
        _record_result(
            notification_id,
            Status.SENT,
            log,
            provider_message_id=result.provider_message_id,
            last_error_code="",
        )
        logger.info("email_sent", extra={**log, "duration_ms": duration_ms})


def _run_after_send(after_send: AfterSend, notification: Notification, log: dict) -> None:
    """The email is out: a failing hook must not turn that into FAILED or leave PROCESSING."""
    try:
        after_send(notification)
    except Exception:  # logged with its traceback, never swallowed silently (rules.md §7.4)
        logger.warning("after_send_failed", extra=log, exc_info=True)


def _build_message(notification: Notification, context: dict[str, Any]) -> EmailMessage:
    """Render the notification's pinned template version. Raises TemplateError."""
    rendered = render_email(notification.template, context)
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
