"""Celery tasks: send one notification, and housekeeping (architecture.md §5.1 to §5.3, §9).

Tasks take the notification ID only, never a model or a secret (rules.md §6): an OTP task's
message never carries the code. The work is in services.deliver() and, for OTP emails,
apps.otp.services.deliver_otp(); this module only turns their result into a Celery retry.
Queues come from routing.TASK_ROUTES: send_email runs on `bulk`, send_otp_email on `otp`,
the housekeeping tasks on `maintenance` (sent by Celery beat, settings.CELERY_BEAT_SCHEDULE).

Retries (rules.md §7.3): deliver() decides. For a transient error with retries left it puts
the row back to QUEUED and returns the wait; the task then reschedules itself with that
countdown. Permanent errors and bugs are final inside deliver() and never come back here.
`max_retries=None` because the limit is deliver()'s, counted in the database.
"""

import logging
from collections.abc import Callable

from celery import Task, shared_task
from celery.exceptions import Reject
from django.db import InterfaceError, OperationalError

from apps.notifications import outbox, retry, routing, services
from apps.notifications.enums import Kind
from apps.otp import services as otp_services

logger = logging.getLogger(__name__)


@shared_task(name=routing.SEND_EMAIL_TASK, bind=True, max_retries=None)
def send_email(self, notification_id: str) -> None:
    """Send one standard notification.

    Idempotent: deliver() claims the row (QUEUED -> PROCESSING) before sending, so a duplicate
    message is a no-op. Side effects: those of services.deliver() (DB updates, one provider
    call, logs with IDs only), and a new task message when the send is retried.
    """
    _send(self, services.deliver, notification_id, kind=Kind.STANDARD)


@shared_task(name=routing.SEND_OTP_EMAIL_TASK, bind=True, max_retries=None)
def send_otp_email(self, notification_id: str) -> None:
    """Send one OTP notification, on the dedicated `otp` worker pool.

    Reads the code from its encrypted delivery copy in Redis, sends, then deletes the copy. An
    expired, superseded or already used code is never sent: the row ends CANCELLED, and a
    retry is never scheduled past the code's expiry. Idempotent like send_email. Side
    effects: those of apps.otp.services.deliver_otp().
    """
    _send(self, otp_services.deliver_otp, notification_id, kind=Kind.OTP)


@shared_task(name=routing.RECOVER_STALE_TASK)
def recover_stale_processing() -> None:
    """Every minute: take over sends whose worker died and republish lost tasks.

    Idempotent: a recovered row no longer matches. Side effects: those of
    services.recover_stale() (UPDATEs, outbox INSERTs, maybe dead letters).
    """
    counts = services.recover_stale()
    if any(counts.values()):
        logger.warning("stale_notifications_recovered", extra=counts)


@shared_task(name=routing.PRUNE_OUTBOX_TASK)
def prune_outbox() -> None:
    """Daily: delete outbox events published more than OUTBOX_RETENTION_DAYS ago.

    Idempotent. Side effect: one DELETE.
    """
    logger.info("outbox_pruned", extra={"deleted": outbox.prune()})


def _send(
    task: Task, deliver: Callable[[str], services.Delivery], notification_id: str, *, kind: Kind
) -> None:
    """Run `deliver` and reschedule the task when the send may be tried again."""
    log = {"notification_id": notification_id, "task_id": task.request.id}
    try:
        delivery = deliver(notification_id)
    except (OperationalError, InterfaceError) as exc:
        # The database is down, so deliver() could record nothing. Come back later; if that
        # keeps failing, give up here and leave the row to recover_stale_processing.
        retries = task.request.retries
        if retries >= retry.max_retries(kind):
            logger.error("delivery_abandoned", extra={**log, "error": type(exc).__name__})
            raise
        logger.warning("delivery_postponed", extra={**log, "error": type(exc).__name__})
        raise task.retry(countdown=retry.calculate_retry_delay(kind, retries), exc=exc) from exc

    if delivery.retry_in is None:
        return
    try:
        raise task.retry(countdown=delivery.retry_in)
    except Reject as exc:
        # Celery could not send the retry message (broker down) and would drop the task. The
        # row is already QUEUED, so an outbox event that is due after the same wait replaces
        # the message; the relay publishes it once the broker is back.
        logger.warning("retry_publish_failed", extra={**log, "error": type(exc.reason).__name__})
        services.requeue_after_broker_error(notification_id, delay_seconds=delivery.retry_in)
