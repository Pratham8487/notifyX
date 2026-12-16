"""Measure one Locust run from the database (phases.md task 6.3).

Locust only sees the API's answer. This script reads what the workers did with the run's
notifications afterwards: queue wait, delivery time, throughput, failures, retries, dead
letters and duplicate sends. It waits until every notification of the run is final.

    python load_tests/measure.py --run <run id>            # the id locustfile.py printed
    python load_tests/measure.py --run <run id> --json     # also load_tests/results/<id>.json

Times (all from PostgreSQL's clock, so the API, the workers and this script agree):
    queue wait   queued_at -> processing_started_at   how long the task sat in its queue
    delivery     created_at -> sent_at                from the API's 202 to the provider's OK

Read-only, local development stack only. API latency (p50/p95/p99) is in Locust's own report;
CPU and memory come from `docker stats`.
"""

import argparse
import bisect
import json
import math
import os
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")
os.environ.setdefault("LOG_LEVEL", "WARNING")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from django.db.models import Q  # noqa: E402
from redis.exceptions import RedisError  # noqa: E402

from apps.core.redis import cache_redis  # noqa: E402
from apps.notifications.enums import Kind, Status  # noqa: E402
from apps.notifications.models import DeadLetter, Notification, OutboxEvent  # noqa: E402
from apps.providers.fake import SENDS_KEY  # noqa: E402

FINAL = (Status.SENT, Status.FAILED, Status.CANCELLED)
# A publish slower than this did not go through the fast path.
LATE_MS = 1000
RESULTS_DIR = Path(__file__).resolve().parent / "results"
FIELDS = (
    "id",
    "kind",
    "status",
    "attempt_count",
    "provider_message_id",
    "created_at",
    "queued_at",
    "processing_started_at",
    "sent_at",
)


def rows_of(run: str):
    """The run's bulk (-b) and OTP (-o) notifications; never the provider probe (-p0)."""
    prefix = f"load-{run}-"
    return Notification.objects.filter(
        Q(recipient__startswith=f"{prefix}b") | Q(recipient__startswith=f"{prefix}o")
    )


def wait_until_final(rows, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    last_shown = None
    while True:
        waiting = rows.exclude(status__in=FINAL).count()
        if not waiting:
            return True
        if time.monotonic() > deadline:
            return False
        if waiting != last_shown:
            print(f"  waiting for {waiting} notifications ...", flush=True)
            last_shown = waiting
        time.sleep(2)


def percentile(sorted_values: list[float], percent: float) -> float:
    """Nearest-rank percentile: the smallest value with at least `percent` % at or below it."""
    rank = max(1, math.ceil(percent / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


def spread(values: list[float]) -> dict | None:
    """p50, p95, p99 and max in milliseconds, or None without values."""
    if not values:
        return None
    ordered = sorted(values)
    return {
        "count": len(ordered),
        "p50_ms": round(percentile(ordered, 50)),
        "p95_ms": round(percentile(ordered, 95)),
        "p99_ms": round(percentile(ordered, 99)),
        "max_ms": round(ordered[-1]),
    }


def millis(start, end) -> float:
    return (end - start).total_seconds() * 1000


def measure_kind(rows: list[dict]) -> dict:
    sent = [row for row in rows if row["sent_at"]]
    # First attempts only: a retry queues the notification again and moves queued_at.
    publish_delays = [
        millis(row["created_at"], row["queued_at"])
        for row in rows
        if row["queued_at"] and row["attempt_count"] <= 1
    ]
    result = {
        "total": len(rows),
        "statuses": dict(Counter(row["status"] for row in rows)),
        "retried": sum(1 for row in rows if row["attempt_count"] > 1),
        "queue_wait": spread(
            [
                millis(row["queued_at"], row["processing_started_at"])
                for row in rows
                if row["queued_at"] and row["processing_started_at"]
            ]
        ),
        "delivery": spread([millis(row["created_at"], row["sent_at"]) for row in sent]),
        # Scenario D. Publish delay: accepted until its task reached the broker. The fast
        # path takes milliseconds; anything late was published by the outbox relay or the
        # recovery task.
        "retried_sent": sum(
            1 for row in rows if row["attempt_count"] > 1 and row["status"] == Status.SENT
        ),
        "publish_delay": spread(publish_delays),
        "publish_delay_late": spread([value for value in publish_delays if value > LATE_MS]),
        "sent_per_second": None,
        "accepted_per_second": None,
    }
    if sent:
        first_created = min(row["created_at"] for row in rows)
        seconds = (max(row["sent_at"] for row in sent) - first_created).total_seconds()
        result["sent_per_second"] = round(len(sent) / seconds, 2) if seconds else None
    if len(rows) > 1:
        created = sorted(row["created_at"] for row in rows)
        seconds = (created[-1] - created[0]).total_seconds()
        result["accepted_per_second"] = round(len(rows) / seconds, 2) if seconds else None
    return result


def bulk_backlog_at_otps(bulk: list[dict], otps: list[dict]) -> dict | None:
    """How many bulk emails were accepted but not yet sent when each OTP was queued: the
    backlog the OTP had to get past. Without a backlog a run shows nothing about isolation."""
    moments = [row["queued_at"] for row in otps if row["queued_at"]]
    if not bulk or not moments:
        return None
    created = sorted(row["created_at"] for row in bulk)
    sent = sorted(row["sent_at"] for row in bulk if row["sent_at"])
    backlog = sorted(
        bisect.bisect_right(created, moment) - bisect.bisect_right(sent, moment)
        for moment in moments
    )
    return {"min": backlog[0], "median": backlog[len(backlog) // 2], "max": backlog[-1]}


def fake_sends(ids: list[str]) -> list[int] | None:
    """How often the fake provider accepted each notification (Redis db 1), or None when
    Redis can't be read. The compose workers count their sends there."""
    counts: list[int] = []
    try:
        redis_client = cache_redis()
        for start in range(0, len(ids), 500):
            chunk = ids[start : start + 500]
            counts.extend(int(value or 0) for value in redis_client.hmget(SENDS_KEY, chunk))
    except RedisError:
        return None
    return counts


def show_spread(label: str, values: dict | None) -> None:
    if values is None:
        print(f"  {label:<22} n/a")
        return
    print(
        f"  {label:<22} p50 {values['p50_ms']} ms, p95 {values['p95_ms']} ms, "
        f"p99 {values['p99_ms']} ms, max {values['max_ms']} ms  ({values['count']} emails)"
    )


def show_kind(title: str, result: dict) -> None:
    print()
    print(f"{title}: {result['total']} notifications  {result['statuses']}")
    if not result["total"]:
        return
    show_spread("Queue wait", result["queue_wait"])
    show_spread("Delivery (202 -> sent)", result["delivery"])
    print(f"  {'Accepted by the API':<22} {result['accepted_per_second'] or 'n/a'} per second")
    print(f"  {'Sent by the workers':<22} {result['sent_per_second'] or 'n/a'} per second")
    print(f"  {'Retried':<22} {result['retried']}  (of them sent: {result['retried_sent']})")
    show_spread("Publish delay", result["publish_delay"])
    if result["publish_delay_late"]:
        show_spread(f"  later than {LATE_MS} ms", result["publish_delay_late"])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--run", required=True, help="the run id locustfile.py printed")
    parser.add_argument("--timeout", type=float, default=900, help="seconds to wait (default 900)")
    parser.add_argument("--json", action="store_true", help="also write results/<run>.json")
    args = parser.parse_args()

    if not settings.DEBUG:
        sys.exit("Refusing to run: load tests are for the local development stack only.")

    rows = rows_of(args.run)
    if not rows.exists():
        sys.exit(f"No notifications found for run {args.run!r}.")
    all_final = wait_until_final(rows, args.timeout)

    data = list(rows.values(*FIELDS))
    otps = [row for row in data if row["kind"] == Kind.OTP]
    bulk = [row for row in data if row["kind"] == Kind.STANDARD]
    ids = [str(row["id"]) for row in data]

    reasons = dict(
        Counter(DeadLetter.objects.filter(notification_id__in=ids).values_list("reason", flat=True))
    )
    unpublished = OutboxEvent.objects.filter(
        aggregate_id__in=ids, published_at__isnull=True
    ).count()
    sends = fake_sends(ids)
    not_fake = sum(
        1
        for row in data
        if row["provider_message_id"] and not row["provider_message_id"].startswith("fake-")
    )

    result = {
        "run": args.run,
        "all_final": all_final,
        "otp": measure_kind(otps),
        "bulk": measure_kind(bulk),
        "bulk_backlog_when_otp_queued": bulk_backlog_at_otps(bulk, otps),
        "dead_letters": reasons,
        "unpublished_outbox_events": unpublished,
        "duplicates": None if sends is None else sum(1 for count in sends if count > 1),
        "extra_sends": None if sends is None else sum(count - 1 for count in sends if count > 1),
        "not_fake_provider": not_fake,
    }

    print()
    print(f"Run {args.run}: {len(data)} notifications")
    show_kind("OTP", result["otp"])
    show_kind("Bulk", result["bulk"])
    print()
    backlog = result["bulk_backlog_when_otp_queued"]
    if backlog:
        print(
            f"Bulk backlog when an OTP was queued: min {backlog['min']}, "
            f"median {backlog['median']}, max {backlog['max']}"
        )
    print(f"Dead letters: {reasons or 0}")
    print(f"Unpublished outbox events: {unpublished}")
    if sends is None:
        print("Duplicates: unknown (Redis db 1 could not be read)")
    else:
        print(
            f"Sent more than once: {result['duplicates']} notifications, "
            f"{result['extra_sends']} extra sends"
        )
    if not all_final:
        print("WARNING: timed out before every notification was final.")
    if not_fake:
        print(f"WARNING: {not_fake} emails did not go through the fake provider.")

    if args.json:
        RESULTS_DIR.mkdir(exist_ok=True)
        path = RESULTS_DIR / f"{args.run}.json"
        path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"Written to load_tests/results/{path.name}")
    return 0 if all_final else 1


if __name__ == "__main__":
    sys.exit(main())
