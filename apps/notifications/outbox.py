"""Transactional outbox (architecture.md §5.1, §9, decision D3; PRD FR-6.4).

A notification and the event that says "publish its task" are written in one database
transaction, so a broker outage can delay a notification but never lose it:

    enqueue_event()   INSERT the event, inside the caller's transaction
    dispatch()        fast path: the API publishes its own event right after the commit
    relay_batch()     safety net: the relay process publishes whatever is still unpublished

A publisher first reserves events (FOR UPDATE SKIP LOCKED, then `available_at` moves
OUTBOX_CLAIM_SECONDS ahead) in a short transaction, and publishes after it: no network call
runs inside a transaction (rules.md golden rule 7), and the fast path and the relay never
publish the same event at the same time. If a publisher dies after publishing but before
marking the event, the event is published again once its reservation ends; the worker's claim
makes that second task a no-op (at-least-once, architecture decision D4).
"""

import logging
import time
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID

from celery import current_app
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.db.models.functions import Now
from django.utils import timezone
from kombu.exceptions import OperationalError as BrokerError

from apps.core import metrics
from apps.core import redis as core_redis
from apps.core.redis import client_for
from apps.notifications import routing
from apps.notifications.enums import Kind, Status
from apps.notifications.models import Notification, OutboxEvent

logger = logging.getLogger(__name__)

DISPATCH_EVENT = "notification.dispatch"
# kombu's Redis transport names a queue's list for priority step N "<queue><sep>N".
_PRIORITY_SEPARATOR = "\x06\x16"

# time.monotonic() until which this process leaves new events to the relay (see dispatch()).
_fast_path_paused_until = 0.0


@dataclass(frozen=True)
class RelayResult:
    """What one relay_batch() did. `broker_down` tells the relay loop to back off."""

    claimed: int = 0
    published: int = 0
    broker_down: bool = False


def enqueue_event(notification: Notification, *, delay_seconds: float = 0) -> OutboxEvent:
    """Store the event that publishes `notification`'s send task.

    Call it inside the transaction that creates or changes the notification. The queue follows
    the kind, never client input (PRD FR-5.3); a standard email's priority orders it inside
    the bulk queue. `delay_seconds` holds the event back, for a retry that has to wait.
    Side effect: one INSERT. The payload carries IDs only.
    """
    task_name = routing.TASK_FOR_KIND[notification.kind]
    is_standard = notification.kind == Kind.STANDARD
    event = OutboxEvent(
        event_type=DISPATCH_EVENT,
        aggregate_id=notification.id,
        task_name=task_name,
        queue=routing.TASK_ROUTES[task_name]["queue"],
        priority=routing.BROKER_PRIORITY[notification.priority] if is_standard else None,
        payload={"notification_id": str(notification.id)},
    )
    if delay_seconds > 0:
        event.available_at = Now() + timedelta(seconds=delay_seconds)
    event.save(force_insert=True)
    return event


def dispatch(event_id: int) -> bool:
    """Fast path: publish one event right after its transaction committed.

    Meant for transaction.on_commit, so it never raises: any failure is logged and the relay
    publishes the event later (rules.md §5, §7.4). After a broker error this process skips the
    fast path for OUTBOX_FAST_PATH_PAUSE_SECONDS, so requests don't each wait for a broker
    that is down; it also skips while another Redis use of this process found the broker's
    server down (apps/core/redis.py). Returns True when the task was published by this call.
    Side effects: UPDATEs on the event and the notification, one broker publish, logs.
    """
    if time.monotonic() < _fast_path_paused_until:
        return False
    if not core_redis.may_use(settings.CELERY_BROKER_URL):
        return False  # the broker's server was unreachable a moment ago (rate limit, OTP store)
    try:
        return _dispatch(event_id)
    except Exception:  # logged with its traceback; the event stays for the relay
        logger.exception("outbox_fast_path_failed", extra={"event_id": event_id})
        return False


def _dispatch(event_id: int) -> bool:
    global _fast_path_paused_until
    events = _claim(limit=1, event_id=event_id)
    if not events:
        return False  # the relay took it first
    try:
        _publish(events[0])
    except BrokerError as exc:
        _fast_path_paused_until = time.monotonic() + settings.OUTBOX_FAST_PATH_PAUSE_SECONDS
        core_redis.mark_down(settings.CELERY_BROKER_URL)
        _release([event_id], error=type(exc).__name__)
        logger.warning(
            "outbox_publish_failed",
            extra={"event_id": event_id, "error": type(exc).__name__, "path": "fast"},
        )
        return False
    core_redis.mark_up(settings.CELERY_BROKER_URL)
    return True


def relay_batch() -> RelayResult:
    """Publish up to OUTBOX_BATCH_SIZE unpublished events that are due, oldest first.

    The body of the relay loop (manage.py run_outbox_relay). On the first broker error it
    stops, gives the unpublished rest of the batch back and reports `broker_down`; the failed
    event waits with a growing backoff. Database errors are raised to the caller.
    Side effects: UPDATEs on events and notifications, broker publishes, logs with IDs only.
    """
    events = _claim(limit=settings.OUTBOX_BATCH_SIZE)
    published = 0
    for position, event in enumerate(events):
        try:
            _publish(event)
        except BrokerError as exc:
            error = type(exc).__name__
            _back_off(event, error=error)
            _release([later.id for later in events[position + 1 :]], error="")
            logger.warning(
                "outbox_publish_failed",
                extra={"event_id": event.id, "error": error, "path": "relay"},
            )
            return RelayResult(claimed=len(events), published=published, broker_down=True)
        published += 1
    return RelayResult(claimed=len(events), published=published)


def measure() -> tuple[int, float]:
    """Set the outbox gauges and return them: how many events are due and unpublished, and
    the age in seconds of the oldest (0 when there is none). Events that are held back (a
    retry's wait, a reservation, a backoff) are not due and don't count.

    Called by the relay loop every few seconds. Side effect: two small queries.
    """
    due = OutboxEvent.objects.filter(published_at__isnull=True, available_at__lte=Now())
    oldest = due.order_by("id").values_list("created_at", flat=True).first()
    unpublished = due.count() if oldest is not None else 0
    lag = (timezone.now() - oldest).total_seconds() if oldest is not None else 0.0
    metrics.outbox_measured(unpublished=unpublished, lag_seconds=lag)
    return unpublished, lag


def measure_queues() -> dict[str, int]:
    """Set the queue-length gauges and return them: the task messages waiting in each Celery
    queue. With the Redis broker a queue is one list per priority step (the first under the
    queue's own name, the others with kombu's separator and the step), so their lengths are
    added up.

    Called by the relay loop every few seconds. Side effect: one Redis round trip to the
    broker database (db 0), read-only. Raises redis.RedisError if the broker is down.
    """
    names = [queue.name for queue in routing.TASK_QUEUES]
    steps = routing.PRIORITY_STEPS
    with client_for(settings.CELERY_BROKER_URL).pipeline(transaction=False) as pipe:
        for name in names:
            for step in steps:
                pipe.llen(f"{name}{_PRIORITY_SEPARATOR}{step}" if step else name)
        counts = pipe.execute()
    lengths = {
        name: sum(counts[index * len(steps) : (index + 1) * len(steps)])
        for index, name in enumerate(names)
    }
    for name, length in lengths.items():
        metrics.queue_measured(queue=name, length=length)
    return lengths


def prune(*, older_than_days: int | None = None) -> int:
    """Delete published events older than the retention (OUTBOX_RETENTION_DAYS).

    Unpublished events are never deleted. Returns the number of rows deleted.
    """
    days = settings.OUTBOX_RETENTION_DAYS if older_than_days is None else older_than_days
    deleted, _per_model = OutboxEvent.objects.filter(
        published_at__lt=Now() - timedelta(days=days)
    ).delete()
    return deleted


def _claim(*, limit: int, event_id: int | None = None) -> list[OutboxEvent]:
    """Reserve unpublished, due events for this publisher, in one short transaction.

    Rows another publisher holds are skipped, not waited for. A reserved event is invisible
    to every publisher for OUTBOX_CLAIM_SECONDS, which is far longer than a publish takes.
    """
    with transaction.atomic():
        due = OutboxEvent.objects.select_for_update(skip_locked=True).filter(
            published_at__isnull=True, available_at__lte=Now()
        )
        if event_id is not None:
            due = due.filter(pk=event_id)
        events = list(due.order_by("id")[:limit])
        if events:
            OutboxEvent.objects.filter(pk__in=[event.id for event in events]).update(
                available_at=Now() + timedelta(seconds=settings.OUTBOX_CLAIM_SECONDS),
                publish_attempts=F("publish_attempts") + 1,
            )
    return events


def _publish(event: OutboxEvent) -> None:
    """Move the notification PENDING -> QUEUED, send its task, then mark the event published.

    The status changes first: a worker that takes the task at once already finds the row
    QUEUED. A row that is neither PENDING nor QUEUED any more (sent, cancelled) needs no task,
    so its event is just marked. Raises the broker's error if the message can't be sent.
    """
    from apps.notifications.services import transition  # services imports this module

    notification_id = event.aggregate_id
    log = {"notification_id": str(notification_id), "task": event.task_name, "event_id": event.id}
    queued = transition(notification_id, Status.QUEUED, allowed_from=[Status.PENDING])
    if not queued and not _is_queued(notification_id):
        _mark_published(event)
        logger.info("outbox_event_skipped", extra=log)
        return
    options = {} if event.priority is None else {"priority": event.priority}
    current_app.send_task(
        event.task_name, args=[str(notification_id)], queue=event.queue, **options
    )
    _mark_published(event)
    logger.info("notification_queued", extra=log)


def _is_queued(notification_id: UUID) -> bool:
    return Notification.objects.filter(pk=notification_id, status=Status.QUEUED).exists()


def _mark_published(event: OutboxEvent) -> None:
    OutboxEvent.objects.filter(pk=event.id).update(published_at=Now(), last_error="")


def _back_off(event: OutboxEvent, *, error: str) -> None:
    """The publish failed: try this event again later, waiting longer each time."""
    # publish_attempts was counted at the claim; the instance still holds the value before it.
    wait = min(settings.OUTBOX_PUBLISH_BACKOFF_MAX_SECONDS, 2 ** min(event.publish_attempts, 10))
    OutboxEvent.objects.filter(pk=event.id).update(
        available_at=Now() + timedelta(seconds=wait), last_error=error
    )


def _release(event_ids: list[int], *, error: str) -> None:
    """Give reserved events back unpublished, so the relay can take them at once."""
    if not event_ids:
        return
    updates = {"available_at": Now()}
    if error:
        updates["last_error"] = error
    else:
        # Never tried: don't count the reservation as a publish attempt.
        updates["publish_attempts"] = F("publish_attempts") - 1
    OutboxEvent.objects.filter(pk__in=event_ids, published_at__isnull=True).update(**updates)
