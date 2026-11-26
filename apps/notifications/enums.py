"""Notification enums and the state machine's transition table (architecture.md §6).

This is the one place that says which status changes are allowed (rules.md §4).
services.transition() enforces it, and nothing else changes a status.
"""

from django.db import models


class Status(models.TextChoices):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    PROCESSING = "PROCESSING"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    BOUNCED = "BOUNCED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class Kind(models.TextChoices):
    """Decides the queue from Phase 2. Clients never choose it: OTP has its own endpoint."""

    STANDARD = "STANDARD"
    OTP = "OTP", "OTP"


class Priority(models.TextChoices):
    """Broker priority inside the bulk queue (Phase 2). The API accepts any case."""

    HIGH = "HIGH"
    NORMAL = "NORMAL"
    LOW = "LOW"


# Each status, and the statuses it may move to.
TRANSITIONS: dict[Status, frozenset[Status]] = {
    Status.PENDING: frozenset({Status.QUEUED, Status.CANCELLED}),
    Status.QUEUED: frozenset({Status.PROCESSING, Status.CANCELLED}),
    Status.PROCESSING: frozenset(
        {
            Status.PROCESSING,  # lease expired (worker died); a redelivered task reclaims it
            Status.QUEUED,  # transient error, retry scheduled
            Status.SENT,
            Status.FAILED,
            Status.CANCELLED,  # OTP expired before the send
            # A webhook can arrive for a row still PROCESSING if the worker crashed after the
            # provider accepted the email.
            Status.DELIVERED,
            Status.BOUNCED,
        }
    ),
    Status.SENT: frozenset({Status.DELIVERED, Status.BOUNCED}),
    Status.DELIVERED: frozenset({Status.BOUNCED}),  # late permanent bounce
    Status.FAILED: frozenset({Status.PENDING}),  # operator replay of a dead letter
    Status.BOUNCED: frozenset(),
    Status.CANCELLED: frozenset(),
}


def can_transition(source: str, target: str) -> bool:
    """True if the state machine allows `source` -> `target`.

    Raises ValueError for an unknown status.
    """
    return Status(target) in TRANSITIONS[Status(source)]
