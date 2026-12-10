"""Notifications: create, queue, send, retry and change status (architecture.md §5, §6; PRD
FR-2, FR-6).

Every status change goes through transition() (rules.md golden rule 5). The API stores a
notification together with its outbox event and publishes it after the commit (outbox.py); a
Celery worker then runs deliver() (tasks.py). The API never calls the email provider
(rules.md golden rule 3).

Delivery is at-least-once with duplicate protection, never exactly-once: a worker claims a
notification before sending, so a second task for it does nothing, but an email the provider
accepted just before its worker died can be sent again.
"""

import hashlib
import json
import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import partial
from typing import Any
from uuid import UUID

import redis
from celery.exceptions import SoftTimeLimitExceeded
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Exists, F, OuterRef, Q
from django.db.models.functions import Now
from django.utils import timezone

from apps.clients.models import APIClient
from apps.core import metrics
from apps.core.exceptions import (
    IdempotencyConflict,
    InvalidTransition,
    NotFound,
    NotifyXError,
    ServiceUnavailable,
    TemplateError,
)
from apps.core.validators import validate_recipient
from apps.email_templates import services as template_services
from apps.email_templates.models import EmailTemplate
from apps.email_templates.rendering import render_email
from apps.notifications import outbox, retry, routing
from apps.notifications.enums import (
    TRANSITIONS,
    AttemptOutcome,
    DeadLetterReason,
    Kind,
    Priority,
    Status,
)
from apps.notifications.models import DeadLetter, Notification, NotificationAttempt, OutboxEvent
from apps.providers.base import EmailMessage, ProviderError, TransientProviderError
from apps.providers.registry import get_provider

logger = logging.getLogger(__name__)

# The lifecycle timestamp each status writes (delivered_at arrives in Phase 5).
TIMESTAMP_FIELDS: dict[Status, str] = {
    Status.QUEUED: "queued_at",
    Status.PROCESSING: "processing_started_at",
    Status.SENT: "sent_at",
    Status.FAILED: "failed_at",
}

# last_error_code of a send whose worker died: the row stayed PROCESSING past its lease.
LEASE_EXPIRED = "lease_expired"

# Errors that may pass on their own, so the send is tried again (rules.md §7.3). Anything
# else is permanent (a provider or template error) or a bug.
TRANSIENT_ERRORS = (
    TransientProviderError,
    ServiceUnavailable,
    redis.ConnectionError,
    redis.TimeoutError,
    OperationalError,
    SoftTimeLimitExceeded,
    TimeoutError,
)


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


@dataclass(frozen=True)
class Delivery:
    """What one deliver() call did.

    `status` is the status the row was moved to, or None when this call did nothing (a
    duplicate task). `retry_in` is set when the send failed with a transient error and may be
    tried again: the row is QUEUED and the task must come back after that many seconds.
    """

    status: Status | None
    retry_in: float | None = None


def create_notification(
    api_client: APIClient,
    *,
    recipient: str,
    template_name: str,
    context: dict[str, Any] | None = None,
    priority: str = Priority.NORMAL,
    idempotency_key: str | None = None,
    request_fingerprint: str | None = None,
) -> Notification:
    """Validate, test-render and store a new PENDING notification, then queue it after commit.

    The client's latest active version of `template_name` is pinned on the row. The render
    only proves that the context is complete and safe; the email is rendered again from the
    pinned version when it is sent. `idempotency_key` and `request_fingerprint` are stored as
    given; accept_notification() is the caller that handles a repeated key.

    Side effects: the notification and its outbox event are INSERTed in one transaction
    (PRD FR-6.4), and outbox.dispatch() is registered with transaction.on_commit. Outside a
    transaction (the API) it runs at once, so the row is normally QUEUED when this returns;
    if the broker is down it stays PENDING and the outbox relay queues it later. Raises
    ValidationError (on "recipient"), TemplateError (unknown template, undefined variable,
    sandbox violation) or IntegrityError (the key is taken); nothing is stored then. Never
    logs the recipient or the context.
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

    with transaction.atomic():
        notification = Notification.objects.create(
            api_client=api_client,
            template=template,
            kind=Kind.STANDARD,
            priority=Priority(priority),
            recipient=recipient,
            context=context,
            idempotency_key=idempotency_key,
            request_fingerprint=request_fingerprint,
        )
        _queue_after_commit(notification)
    metrics.notification_created(kind=notification.kind, priority=notification.priority)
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


def accept_notification(
    api_client: APIClient,
    *,
    recipient: str,
    template_name: str,
    context: dict[str, Any] | None = None,
    priority: str = Priority.NORMAL,
    idempotency_key: str | None = None,
) -> tuple[Notification, bool]:
    """create_notification() for the API, honouring an Idempotency-Key (PRD FR-2.3).

    Returns (notification, created). Without a key it always creates. With a key the client
    has used before, nothing is created: the same body returns the original notification
    (created is False), a different body raises IdempotencyConflict. Two requests racing with
    one new key create one notification: the database's unique constraint stops the second,
    which then returns the first's.

    The fingerprint covers the values as given, so pass them validated and normalized (the
    API's serializer does). Side effects and other errors: see create_notification().
    """
    if idempotency_key is None:
        notification = create_notification(
            api_client,
            recipient=recipient,
            template_name=template_name,
            context=context,
            priority=priority,
        )
        return notification, True

    fingerprint = request_fingerprint(
        recipient=recipient, template_name=template_name, context=context, priority=priority
    )
    existing = _find_by_idempotency_key(api_client, idempotency_key, fingerprint)
    if existing is not None:
        return existing, False
    try:
        notification = create_notification(
            api_client,
            recipient=recipient,
            template_name=template_name,
            context=context,
            priority=priority,
            idempotency_key=idempotency_key,
            request_fingerprint=fingerprint,
        )
    except IntegrityError:
        # A request with the same key committed between the lookup and the INSERT.
        existing = _find_by_idempotency_key(api_client, idempotency_key, fingerprint)
        if existing is None:
            raise
        return existing, False
    return notification, True


def request_fingerprint(
    *, recipient: str, template_name: str, context: dict[str, Any] | None, priority: str
) -> str:
    """SHA-256 (hex) of a create request's body, with the keys in a fixed order."""
    body = {
        "recipient": recipient,
        "template": template_name,
        "priority": str(priority),
        "context": context or {},
    }
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _find_by_idempotency_key(
    api_client: APIClient, idempotency_key: str, fingerprint: str
) -> Notification | None:
    existing = Notification.objects.filter(
        api_client=api_client, idempotency_key=idempotency_key
    ).first()
    if existing is not None and existing.request_fingerprint != fingerprint:
        raise IdempotencyConflict
    return existing


def _queue_after_commit(notification: Notification) -> OutboxEvent:
    """Store the notification's outbox event and publish it right after the commit (the fast
    path). Call inside the transaction that wrote the notification."""
    event = outbox.enqueue_event(notification)
    # Only the event's ID reaches the callback, never a model instance.
    transaction.on_commit(partial(outbox.dispatch, event.id))
    return event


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

    Side effects: the notification and its outbox event INSERTed in one transaction,
    outbox.dispatch() registered with transaction.on_commit (see create_notification), a log
    line with IDs only.
    """
    with transaction.atomic():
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
        _queue_after_commit(notification)
    metrics.notification_created(kind=notification.kind, priority=notification.priority)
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


def transition(
    notification_id: UUID | str,
    to: Status | str,
    *,
    allowed_from: Iterable[Status | str],
    condition: Q | None = None,
    **fields: Any,
) -> bool:
    """Move a notification to `to`, but only if its status is still one of `allowed_from`.

    One conditional `UPDATE ... WHERE id = %s AND status IN (allowed_from)`. PostgreSQL
    re-checks the status itself, so when callers race, exactly one wins. The UPDATE writes
    the status, the lifecycle timestamp for `to` and `updated_at` (both from the database
    clock), plus `fields`, e.g. `provider_message_id=...` or `attempt_count=F(...) + 1`.
    `condition` narrows the WHERE further, e.g. to a PROCESSING row whose lease has expired.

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
    rows = Notification.objects.filter(pk=notification_id, status__in=sources)
    if condition is not None:
        rows = rows.filter(condition)
    return rows.update(**updates) == 1


def deliver(
    notification_id: UUID | str,
    *,
    extra_context: ExtraContext | None = None,
    after_send: AfterSend | None = None,
) -> Delivery:
    """Render and send one notification, then record what happened (architecture.md §5.3).

    The body of the Celery tasks (tasks.py). Idempotent (rules.md golden rule 6): it first
    claims the row, QUEUED -> PROCESSING with attempt_count + 1, so a duplicate task or a row
    that is already handled is left alone. A PROCESSING row is claimed only when its lease
    (PROCESSING_LEASE_SECONDS) has expired, which means the worker that held it died. Every
    claim writes a NotificationAttempt row, closed with the outcome (PRD FR-6.5).

    Outcomes:
    - accepted by the provider: SENT.
    - transient error (TRANSIENT_ERRORS): back to QUEUED with `retry_in` set, while retries
      are left and, for an OTP, the wait ends before the code expires; otherwise FAILED plus
      a dead letter (retries exhausted).
    - permanent provider error, or a template that no longer renders: FAILED, no retry.
    - anything else is a bug: FAILED plus a dead letter, logged with its traceback, never
      retried blindly.
    - an OTP that expired or was superseded: CANCELLED, nothing is sent.

    Optional hooks, used for OTP emails (apps/otp/services.py): `extra_context(notification)`
    returns values merged into the stored context in memory only (the code), or raises
    DeliveryCancelled. `after_send(notification)` runs once the provider has accepted the
    email; if it fails, that is logged and the row is still SENT.

    Side effects: the claim (UPDATE + INSERT) and the result (UPDATEs, maybe a DeadLetter)
    each in their own short transaction, never around the send (rules.md §5); one
    provider.send(), a network call; the hooks' own; logs with IDs, the provider and the error
    code only. A failed send never raises; a database error does, and leaves the row to the
    lease recovery.
    """
    claimed = _claim(notification_id)
    if claimed is None:
        logger.info("delivery_skipped", extra={"notification_id": str(notification_id)})
        return Delivery(status=None)
    notification, attempt = claimed
    kind = notification.kind
    if notification.queued_at and notification.processing_started_at:
        waited = notification.processing_started_at - notification.queued_at
        metrics.queue_waited(
            queue=routing.TASK_ROUTES[routing.TASK_FOR_KIND[kind]]["queue"],
            seconds=waited.total_seconds(),
        )

    log = {
        "notification_id": str(notification_id),
        "provider": attempt.provider,
        "attempt": attempt.attempt_number,
    }
    started = None
    try:
        provider = get_provider()
        context = notification.context
        if extra_context is not None:
            context = {**context, **extra_context(notification)}
        message = _build_message(notification, context)
        started = time.monotonic()
        result = provider.send(message)
    except DeliveryCancelled as exc:
        _finish(
            attempt,
            Status.CANCELLED,
            outcome=AttemptOutcome.CANCELLED,
            log=log,
            error_code=exc.code,
            last_error_code=exc.code,
        )
        metrics.send_finished(
            kind=kind, provider=attempt.provider, outcome=AttemptOutcome.CANCELLED, duration_ms=None
        )
        logger.info("delivery_cancelled", extra={**log, "reason": exc.code})
        return Delivery(status=Status.CANCELLED)
    except Exception as exc:  # classified below; a bug fails the row rather than leave it stuck
        return _handle_failure(notification, attempt, exc, _elapsed_ms(started), log)

    duration_ms = _elapsed_ms(started)
    if after_send is not None:
        _run_after_send(after_send, notification, log)
    _finish(
        attempt,
        Status.SENT,
        outcome=AttemptOutcome.SUCCESS,
        log=log,
        duration_ms=duration_ms,
        attempt_provider_message_id=result.provider_message_id,
        provider_message_id=result.provider_message_id,
        last_error_code="",
    )
    metrics.send_finished(
        kind=kind,
        provider=attempt.provider,
        outcome=AttemptOutcome.SUCCESS,
        duration_ms=duration_ms,
    )
    _observe_end_to_end(notification)
    logger.info("email_sent", extra={**log, "duration_ms": duration_ms})
    return Delivery(status=Status.SENT)


def recover_stale(*, limit: int = 500) -> dict[str, int]:
    """Put notifications that lost their worker or their task back in motion (PRD FR-6.7).

    The body of the recover_stale_processing task, run every minute. Two cases:

    - PROCESSING past the lease: the worker died mid-send. The row goes back to QUEUED with a
      new outbox event, or to FAILED with a dead letter once its attempts are used up (a
      message that kills its worker every time must not loop for ever). The email may already
      have gone out, so the next send can be a duplicate: the at-least-once limit.
    - QUEUED for longer than STALE_QUEUED_SECONDS with no recent outbox event: its task was
      lost (a killed worker takes its prefetched tasks with it, and the broker hands them out
      again only after its visibility timeout). It gets a new outbox event. If the old task
      does show up later, the claim makes it a no-op.

    At most `limit` rows per case and run. Side effects: UPDATEs, INSERTs, logs with IDs only;
    the relay publishes the new events. Returns the three counts.
    """
    counts = {"requeued": 0, "dead_lettered": 0, "republished": 0}

    lease_cutoff = Now() - timedelta(seconds=settings.PROCESSING_LEASE_SECONDS)
    expired = Notification.objects.filter(
        status=Status.PROCESSING, processing_started_at__lt=lease_cutoff
    )
    for pk in list(expired.order_by("processing_started_at").values_list("pk", flat=True)[:limit]):
        with transaction.atomic():
            notification = expired.select_for_update(skip_locked=True).filter(pk=pk).first()
            if notification is None:
                continue  # finished or taken over meanwhile
            _close_abandoned_attempts(pk)
            if _attempts_this_run(notification) > retry.max_retries(notification.kind):
                transition(
                    pk,
                    Status.FAILED,
                    allowed_from=[Status.PROCESSING],
                    last_error_code=LEASE_EXPIRED,
                )
                _dead_letter(
                    pk,
                    DeadLetterReason.RETRIES_EXHAUSTED,
                    LEASE_EXPIRED,
                    kind=notification.kind,
                )
                outcome = "dead_lettered"
            else:
                transition(
                    pk,
                    Status.QUEUED,
                    allowed_from=[Status.PROCESSING],
                    last_error_code=LEASE_EXPIRED,
                )
                outbox.enqueue_event(notification)
                outcome = "requeued"
        counts[outcome] += 1
        logger.warning(
            "stale_processing_recovered", extra={"notification_id": str(pk), "result": outcome}
        )

    queued_cutoff = Now() - timedelta(seconds=settings.STALE_QUEUED_SECONDS)
    recent_event = OutboxEvent.objects.filter(
        aggregate_id=OuterRef("pk"), created_at__gte=queued_cutoff
    )
    waiting = Notification.objects.filter(status=Status.QUEUED, queued_at__lt=queued_cutoff)
    stale = waiting.filter(~Exists(recent_event)).order_by("queued_at")
    for pk in list(stale.values_list("pk", flat=True)[:limit]):
        with transaction.atomic():
            notification = waiting.select_for_update(skip_locked=True).filter(pk=pk).first()
            if notification is None:
                continue
            outbox.enqueue_event(notification)
        counts["republished"] += 1
        logger.warning("stale_queued_republished", extra={"notification_id": str(pk)})

    return counts


def requeue_after_broker_error(notification_id: UUID | str, *, delay_seconds: float) -> None:
    """Keep a retry alive when its task could not be sent back to the broker.

    deliver() put the row back to QUEUED and the task then tried to reschedule itself, but the
    broker was down. An outbox event that becomes due after `delay_seconds` replaces the lost
    task; the relay publishes it once the broker is back. Side effect: one INSERT.
    """
    notification = Notification.objects.get(pk=notification_id)
    outbox.enqueue_event(notification, delay_seconds=delay_seconds)


def replay_dead_letter(dead_letter_id: int) -> bool:
    """Send a dead-lettered notification again: FAILED -> PENDING plus a new outbox event.

    Returns False, changing nothing, for an OTP notification (its code has expired; never
    replayed), for a notification that is no longer FAILED (already replayed), or for an
    unknown ID. The notification gets a full set of retries again, and the dead letter stays
    as history with its replay count. Side effects: UPDATEs and one INSERT in one transaction,
    outbox.dispatch() after the commit, a log line with IDs only.
    """
    with transaction.atomic():
        dead_letter = DeadLetter.objects.select_for_update().filter(pk=dead_letter_id).first()
        if dead_letter is None:
            return False
        notification = Notification.objects.get(pk=dead_letter.notification_id)
        if notification.kind == Kind.OTP:
            return False
        if not transition(notification.id, Status.PENDING, allowed_from=[Status.FAILED]):
            return False
        DeadLetter.objects.filter(pk=dead_letter.pk).update(
            replay_count=F("replay_count") + 1, last_replayed_at=Now(), updated_at=Now()
        )
        _queue_after_commit(notification)
    logger.info(
        "dead_letter_replayed",
        extra={"notification_id": str(notification.id), "dead_letter_id": dead_letter.pk},
    )
    return True


def _claim(notification_id: UUID | str) -> tuple[Notification, NotificationAttempt] | None:
    """Take the notification for sending, or return None if it isn't this task's to take.

    One transaction: the conditional UPDATE (QUEUED, or PROCESSING past its lease, to
    PROCESSING with attempt_count + 1), then the attempt row with that number.
    """
    lease = timedelta(seconds=settings.PROCESSING_LEASE_SECONDS)
    with transaction.atomic():
        claimed = transition(
            notification_id,
            Status.PROCESSING,
            allowed_from=[Status.QUEUED, Status.PROCESSING],
            condition=Q(status=Status.QUEUED) | Q(processing_started_at__lt=Now() - lease),
            attempt_count=F("attempt_count") + 1,
        )
        if not claimed:
            return None
        notification = Notification.objects.select_related("api_client", "template").get(
            pk=notification_id
        )
        _close_abandoned_attempts(notification.id)  # a lease takeover: the old worker is gone
        attempt = NotificationAttempt.objects.create(
            notification=notification,
            attempt_number=notification.attempt_count,
            provider=settings.EMAIL_PROVIDER,
        )
    return notification, attempt


def _close_abandoned_attempts(notification_id: UUID | str) -> None:
    """Close attempts whose worker died. Their outcome stays empty: nobody knows whether the
    provider got the email."""
    NotificationAttempt.objects.filter(
        notification_id=notification_id, finished_at__isnull=True
    ).update(error_code=LEASE_EXPIRED, finished_at=Now())


def _finish(
    attempt: NotificationAttempt,
    to: Status,
    *,
    outcome: AttemptOutcome,
    log: dict[str, Any],
    duration_ms: int | None = None,
    error_code: str = "",
    error_message: str = "",
    attempt_provider_message_id: str | None = None,
    dead_letter: DeadLetterReason | None = None,
    kind: str = Kind.STANDARD,
    **fields: Any,
) -> bool:
    """Record a send's result in one transaction: PROCESSING -> `to` (with `fields`), the
    attempt closed, and a DeadLetter if asked for.

    Returns False if something else moved the row meanwhile: it is then left alone (and no
    dead letter is written), but the attempt is still closed, because the send did happen.
    """
    notification_id = attempt.notification_id
    with transaction.atomic():
        moved = transition(notification_id, to, allowed_from=[Status.PROCESSING], **fields)
        NotificationAttempt.objects.filter(pk=attempt.pk).update(
            outcome=outcome,
            error_code=error_code,
            error_message=error_message,
            provider_message_id=attempt_provider_message_id,
            duration_ms=duration_ms,
            finished_at=Now(),
        )
        if moved and dead_letter is not None:
            _dead_letter(notification_id, dead_letter, f"{error_code}: {error_message}", kind=kind)
    if not moved:
        logger.warning("delivery_result_not_recorded", extra={**log, "target_status": to})
    return moved


def _handle_failure(
    notification: Notification,
    attempt: NotificationAttempt,
    exc: Exception,
    duration_ms: int | None,
    log: dict[str, Any],
) -> Delivery:
    """Classify a failed send (rules.md §7.3), record it, and say whether to retry."""
    outcome, code, message = _classify(exc)
    kind = notification.kind
    metrics.send_finished(
        kind=kind, provider=attempt.provider, outcome=outcome, duration_ms=duration_ms
    )
    log = {**log, "error_code": code}
    result = {"error_code": code, "error_message": message, "duration_ms": duration_ms}

    if outcome == AttemptOutcome.TRANSIENT_ERROR:
        delay = _retry_delay(notification)
        if delay is not None:
            requeued = _finish(
                attempt, Status.QUEUED, outcome=outcome, log=log, last_error_code=code, **result
            )
            if not requeued:
                return Delivery(status=None)
            metrics.retry_scheduled(kind=kind, reason=code)
            logger.warning(
                "email_send_retry_scheduled", extra={**log, "retry_in_s": round(delay, 1)}
            )
            return Delivery(status=Status.QUEUED, retry_in=delay)
        reason = DeadLetterReason.RETRIES_EXHAUSTED
    elif outcome == AttemptOutcome.PERMANENT_ERROR:
        reason = None
    else:
        reason = DeadLetterReason.UNHANDLED_EXCEPTION

    _finish(
        attempt,
        Status.FAILED,
        outcome=outcome,
        log=log,
        dead_letter=reason,
        kind=kind,
        last_error_code=code,
        **result,
    )
    logger.error(
        "email_send_failed",
        extra={**log, "dead_letter": reason or ""},
        # Only a bug needs its traceback; the others are fully described by their code.
        exc_info=exc if outcome == AttemptOutcome.UNHANDLED_ERROR else None,
    )
    return Delivery(status=Status.FAILED)


def _classify(exc: Exception) -> tuple[AttemptOutcome, str, str]:
    """(outcome, error code, sanitized message) for a failed send.

    NotifyX's own errors carry a short code and a fixed message that are safe to store. For
    any other exception only its class name is kept: its text can hold personal data.
    """
    is_ours = isinstance(exc, NotifyXError)
    if isinstance(exc, TRANSIENT_ERRORS):
        if is_ours:
            return AttemptOutcome.TRANSIENT_ERROR, exc.code, exc.message
        if isinstance(exc, redis.RedisError):
            code = "redis_unavailable"
        elif isinstance(exc, OperationalError):
            code = "database_unavailable"
        else:
            code = "send_timeout"
        return AttemptOutcome.TRANSIENT_ERROR, code, type(exc).__name__
    if isinstance(exc, (ProviderError, TemplateError)):
        return AttemptOutcome.PERMANENT_ERROR, exc.code, exc.message
    return AttemptOutcome.UNHANDLED_ERROR, "unhandled_error", type(exc).__name__


def _retry_delay(notification: Notification) -> float | None:
    """Seconds until the next try, or None when the notification must not be retried: its
    retries are used up, or it is an OTP whose code would expire before the retry."""
    attempts = _attempts_this_run(notification)
    if attempts > retry.max_retries(notification.kind):
        return None
    delay = retry.calculate_retry_delay(notification.kind, attempts - 1)
    expires_at = notification.expires_at
    if expires_at is not None and timezone.now() + timedelta(seconds=delay) >= expires_at:
        return None
    return delay


def _attempts_this_run(notification: Notification) -> int:
    """Attempts since the notification was accepted or last replayed, the current one
    included. A replay starts a new run, so it gets its full set of retries again.

    `notification.attempt_count` must be current (read after the claim, or under a lock).
    """
    replayed_at = (
        DeadLetter.objects.filter(notification_id=notification.id, last_replayed_at__isnull=False)
        .values_list("last_replayed_at", flat=True)
        .first()
    )
    if replayed_at is None:
        return notification.attempt_count
    return NotificationAttempt.objects.filter(
        notification_id=notification.id, started_at__gte=replayed_at
    ).count()


def _dead_letter(
    notification_id: UUID | str, reason: DeadLetterReason, last_error: str, *, kind: str
) -> None:
    """Create the notification's dead letter, or refresh it when a replay failed again."""
    DeadLetter.objects.update_or_create(
        notification_id=notification_id, defaults={"reason": reason, "last_error": last_error}
    )
    metrics.dead_lettered(kind=kind, reason=reason)
    logger.error(
        "dead_letter_created", extra={"notification_id": str(notification_id), "reason": reason}
    )


def _observe_end_to_end(notification: Notification) -> None:
    """Record accepted -> SENT, both from the database clock. One primary-key read."""
    sent_at = (
        Notification.objects.filter(pk=notification.pk).values_list("sent_at", flat=True).first()
    )
    if sent_at is not None:
        metrics.sent_end_to_end(
            kind=notification.kind, seconds=(sent_at - notification.created_at).total_seconds()
        )


def _elapsed_ms(started: float | None) -> int | None:
    return None if started is None else round((time.monotonic() - started) * 1000)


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
