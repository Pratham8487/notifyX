"""Queues, task routes and broker priorities: the one place for them (rules.md §4).

NotifyX picks the queue from the notification kind, never from client input (PRD FR-5.3):
OTP emails go to `otp`, every other email to `bulk`, housekeeping to `maintenance`
(architecture.md §9). A client's `priority` only orders messages inside `bulk` (FR-2.7).

config/settings/base.py reads this module while the settings load, so it imports only kombu
at the top: no models and no enums. The enum values below are spelled out, and
check_matches_enums() (run at startup by NotificationsConfig.ready()) makes sure they match.
"""

from django.core.exceptions import ImproperlyConfigured
from kombu import Exchange, Queue

OTP_QUEUE = "otp"
BULK_QUEUE = "bulk"
MAINTENANCE_QUEUE = "maintenance"

SEND_EMAIL_TASK = "notifications.send_email"
SEND_OTP_EMAIL_TASK = "notifications.send_otp_email"
RECOVER_STALE_TASK = "notifications.recover_stale_processing"
PRUNE_OUTBOX_TASK = "notifications.prune_outbox"

# Each queue has its own direct exchange, and its routing key is its name, so a message
# routed to one queue can never reach another.
TASK_QUEUES = tuple(
    Queue(name, Exchange(name, type="direct"), routing_key=name)
    for name in (OTP_QUEUE, BULK_QUEUE, MAINTENANCE_QUEUE)
)

# Routing is by task name (CELERY_TASK_ROUTES).
TASK_ROUTES = {
    SEND_OTP_EMAIL_TASK: {"queue": OTP_QUEUE},
    SEND_EMAIL_TASK: {"queue": BULK_QUEUE},
    RECOVER_STALE_TASK: {"queue": MAINTENANCE_QUEUE},
    PRUNE_OUTBOX_TASK: {"queue": MAINTENANCE_QUEUE},
}

# The task that sends each notification kind (enums.Kind values).
TASK_FOR_KIND = {
    "OTP": SEND_OTP_EMAIL_TASK,
    "STANDARD": SEND_EMAIL_TASK,
}

# Redis serves priority 0 first, the reverse of RabbitMQ. The broker keeps one list per step
# and rounds any other number down to a step, so each level has a step of its own.
PRIORITY_STEPS = [0, 3, 6]
BROKER_PRIORITY = {  # enums.Priority values
    "HIGH": 0,
    "NORMAL": 3,
    "LOW": 6,
}


def check_matches_enums() -> None:
    """Refuse to start if a Kind has no task or a Priority has no broker priority.

    Without this, a new enum value would fail only inside publish(), after the notification
    was committed. Raises ImproperlyConfigured; no side effects.
    """
    from apps.notifications.enums import Kind, Priority  # not at the top: see the docstring

    if set(TASK_FOR_KIND) != set(Kind.values):
        raise ImproperlyConfigured(
            f"routing.TASK_FOR_KIND {sorted(TASK_FOR_KIND)} must match Kind {sorted(Kind.values)}."
        )
    if set(BROKER_PRIORITY) != set(Priority.values):
        raise ImproperlyConfigured(
            f"routing.BROKER_PRIORITY {sorted(BROKER_PRIORITY)} must match Priority "
            f"{sorted(Priority.values)}."
        )
