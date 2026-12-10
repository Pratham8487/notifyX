"""Analytics: what happened to a client's notifications in a time range (PRD FR-8.1).

Read-only aggregate queries on PostgreSQL, always limited to one client and to
`created_at` in [start, end), which the `(api_client, created_at)` index serves. Times come
from the lifecycle timestamps, which are all written by the database clock.

Delivery, bounce and complaint rates are not here: they need the provider's delivery events
(Amazon SES webhooks, phases.md tasks 5.1 and 5.2, deferred). An SMTP server only says that
it accepted an email, so `sent` means "accepted by the provider".
"""

from datetime import datetime
from typing import Any

from django.db.models import Aggregate, Avg, Count, F, FloatField, Func, Q, Sum

from apps.clients.models import APIClient
from apps.notifications.enums import DeadLetterReason, Kind, Status
from apps.notifications.models import DeadLetter, Notification

# Statuses that mean the provider accepted the email.
ACCEPTED = (Status.SENT, Status.DELIVERED, Status.BOUNCED)


class _Seconds(Func):
    """An interval expression as seconds (a float)."""

    template = "EXTRACT(EPOCH FROM %(expressions)s)"
    output_field = FloatField()


class _Percentile95(Aggregate):
    """The 95th percentile, interpolated (PostgreSQL percentile_cont). NULLs are ignored."""

    function = "PERCENTILE_CONT"
    template = "%(function)s(0.95) WITHIN GROUP (ORDER BY %(expressions)s)"
    output_field = FloatField()


def summary(api_client: APIClient, *, start: datetime, end: datetime) -> dict[str, Any]:
    """Counts, rates, latencies, retries and dead letters of `api_client`'s notifications
    created in [start, end).

    Every status and kind is present, with 0 when there was none. A rate or a latency is None
    when there is nothing to compute it from. Side effects: five SELECTs, no writes.
    """
    rows = Notification.objects.filter(
        api_client=api_client, created_at__gte=start, created_at__lt=end
    )

    status_counts = dict(rows.values_list("status").annotate(count=Count("id")).order_by())
    kind_counts = dict(rows.values_list("kind").annotate(count=Count("id")).order_by())
    total = sum(status_counts.values())
    accepted = sum(status_counts.get(status, 0) for status in ACCEPTED)

    queue_wait = _Seconds(F("processing_started_at") - F("queued_at"))
    end_to_end = _Seconds(F("sent_at") - F("created_at"))
    measured = {
        row["kind"]: row
        for row in rows.values("kind")
        .annotate(
            queue_wait_avg=Avg(queue_wait),
            queue_wait_p95=_Percentile95(queue_wait),
            end_to_end_avg=Avg(end_to_end),
            end_to_end_p95=_Percentile95(end_to_end),
        )
        .order_by()
    }

    retries = rows.aggregate(
        retried=Count("id", filter=Q(attempt_count__gt=1)),
        extra_attempts=Sum(F("attempt_count") - 1, filter=Q(attempt_count__gt=1)),
    )
    dead_letter_counts = dict(
        DeadLetter.objects.filter(
            notification__api_client=api_client,
            notification__created_at__gte=start,
            notification__created_at__lt=end,
        )
        .values_list("reason")
        .annotate(count=Count("id"))
        .order_by()
    )

    return {
        "created_after": start,
        "created_before": end,
        "total": total,
        "by_status": {status: status_counts.get(status, 0) for status in Status.values},
        "by_kind": {kind: kind_counts.get(kind, 0) for kind in Kind.values},
        "rates": {
            "sent": _rate(accepted, total),
            "failed": _rate(status_counts.get(Status.FAILED, 0), total),
        },
        "latency": {kind: _latency(measured.get(kind, {})) for kind in Kind.values},
        "retries": {
            "retried_notifications": retries["retried"],
            "extra_attempts": retries["extra_attempts"] or 0,
        },
        "dead_letters": {
            "total": sum(dead_letter_counts.values()),
            "by_reason": {
                reason: dead_letter_counts.get(reason, 0) for reason in DeadLetterReason.values
            },
        },
    }


def _rate(part: int, total: int) -> float | None:
    return round(part / total, 4) if total else None


def _latency(row: dict[str, Any]) -> dict[str, dict[str, float | None]]:
    def seconds(name: str) -> float | None:
        value = row.get(name)
        return None if value is None else round(max(0.0, value), 3)

    return {
        "queue_wait_seconds": {"avg": seconds("queue_wait_avg"), "p95": seconds("queue_wait_p95")},
        "end_to_end_seconds": {"avg": seconds("end_to_end_avg"), "p95": seconds("end_to_end_p95")},
    }
