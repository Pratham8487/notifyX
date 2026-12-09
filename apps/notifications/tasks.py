"""Celery tasks: send one notification (architecture.md §5.1, §5.2, §9).

Tasks take the notification ID only, never a model or a secret (rules.md §6): an OTP task's
message never carries the code. The work is in services.deliver() and, for OTP emails,
apps.otp.services.deliver_otp(). Queues come from routing.TASK_ROUTES: send_email runs on
`bulk`, send_otp_email on `otp`. Retries arrive in Phase 4.
"""

from celery import shared_task

from apps.notifications import routing, services
from apps.otp import services as otp_services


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

    Reads the code from its encrypted delivery copy in Redis, sends, then deletes the copy. An
    expired, superseded or already used code is never sent: the row ends CANCELLED. Idempotent
    like send_email. Side effects: those of apps.otp.services.deliver_otp().
    """
    otp_services.deliver_otp(notification_id)
