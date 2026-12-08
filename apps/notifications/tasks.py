"""Celery tasks: send one notification (architecture.md §5.1, §9).

Tasks take the notification ID only, never a model or a secret (rules.md §6), and leave the
work to services.deliver(). Queues come from routing.TASK_ROUTES: send_email runs on `bulk`,
send_otp_email on `otp`. Retries arrive in Phase 4.
"""

from celery import shared_task

from apps.notifications import routing, services


@shared_task(name=routing.SEND_EMAIL_TASK)
def send_email(notification_id: str) -> None:
    """Send one standard notification.

    Idempotent: deliver() claims the row (QUEUED -> PROCESSING) before sending, so a duplicate
    message is a no-op. Side effects: those of services.deliver() (DB updates, one provider
    call, logs with IDs only).
    """
    services.deliver(notification_id)


@shared_task(name=routing.SEND_OTP_EMAIL_TASK)
def send_otp_email(notification_id: str) -> None:
    """Send one OTP notification, on the dedicated `otp` worker pool.

    Phase 2 stub: the same as send_email. Phase 3 first reads the encrypted delivery copy of
    the code from Redis, and cancels the notification instead when it has expired.
    """
    services.deliver(notification_id)
