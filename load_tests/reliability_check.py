"""Phase 4 reliability checks (phases.md, Phase 4 acceptance criteria).

Creates a batch of standard emails on the local stack, waits until every one has reached a
final status, and reports what happened to them: statuses, attempts, dead letters, and how
often the fake provider accepted each email (duplicates). The faults themselves are injected
from outside while it runs: stop Redis, kill a worker, or start the workers with the fake
provider's fault settings. load_tests/README.md lists the command for each criterion.

Checks, not benchmarks: the numbers are noted, never claimed (formal runs are Phase 6,
documentation/benchmarks.md).

Local stack only, with the worker containers on the fake provider:

    WORKER_EMAIL_PROVIDER=fake docker compose up -d --build worker-otp worker-bulk outbox-relay beat
    python load_tests/reliability_check.py run --count 1000
    python load_tests/reliability_check.py report --run <run id>
    python load_tests/reliability_check.py idempotency
    docker compose up -d worker-otp worker-bulk outbox-relay beat      # back to the .env provider

It writes to the development database: a client "reliability-check" and its template (once),
and the notifications of each run, to rel-<run>-<n>@example.com. The `idempotency` check
rotates that client's API key (the key is used in memory only and never shown).
"""

import argparse
import os
import sys
import time
import uuid
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402
from rest_framework.test import APIClient as HttpClient  # noqa: E402

from apps.clients.models import APIClient  # noqa: E402
from apps.clients.services import create_client, rotate_key  # noqa: E402
from apps.core.exceptions import NotFound  # noqa: E402
from apps.core.redis import cache_redis  # noqa: E402
from apps.email_templates.services import create_template, resolve  # noqa: E402
from apps.notifications.enums import Status  # noqa: E402
from apps.notifications.models import (  # noqa: E402
    DeadLetter,
    Notification,
    NotificationAttempt,
    OutboxEvent,
)
from apps.notifications.services import create_notification  # noqa: E402
from apps.providers.fake import SENDS_KEY  # noqa: E402

CLIENT_NAME = "reliability-check"
TEMPLATE_NAME = "reliability_check"
FINAL = (Status.SENT, Status.FAILED, Status.CANCELLED)


def get_client() -> APIClient:
    client = APIClient.objects.filter(name=CLIENT_NAME).first()
    if client is None:
        client, _raw_key = create_client(CLIENT_NAME)  # the key is never needed or shown
    try:
        resolve(client, TEMPLATE_NAME)
    except NotFound:
        create_template(
            client,
            name=TEMPLATE_NAME,
            subject="Reliability check {{ n }}",
            text_body="Message {{ n }} of run {{ run }}.",
        )
    return client


def rows_of(client: APIClient, run: str):
    return Notification.objects.filter(api_client=client, recipient__startswith=f"rel-{run}-")


def wait_until(condition, timeout: float, step: float = 1.0) -> bool:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(step)
    return True


def fake_sends(ids: list[str]) -> list[int]:
    """How often the fake provider accepted each notification (Redis db 1, fake:sends)."""
    counts: list[int] = []
    redis_client = cache_redis()
    for start in range(0, len(ids), 500):
        chunk = ids[start : start + 500]
        counts.extend(int(value or 0) for value in redis_client.hmget(SENDS_KEY, chunk))
    return counts


def report(client: APIClient, run: str) -> dict:
    rows = list(rows_of(client, run).values_list("id", "status", "attempt_count"))
    ids = [str(row[0]) for row in rows]
    statuses = Counter(row[1] for row in rows)
    attempts = Counter(row[2] for row in rows)
    not_final = sum(count for status, count in statuses.items() if status not in FINAL)

    dead_letters = DeadLetter.objects.filter(notification_id__in=ids)
    reasons = Counter(dead_letters.values_list("reason", flat=True))
    replayed = dead_letters.filter(replay_count__gt=0).count()
    providers = Counter(
        NotificationAttempt.objects.filter(notification_id__in=ids).values_list(
            "provider", flat=True
        )
    )
    open_attempts = NotificationAttempt.objects.filter(notification_id__in=ids, outcome="").count()
    unpublished = OutboxEvent.objects.filter(
        aggregate_id__in=ids, published_at__isnull=True
    ).count()

    sends = fake_sends(ids)
    sent_ids = {str(row[0]) for row in rows if row[1] == Status.SENT}
    duplicates = sum(1 for count in sends if count > 1)
    extra_sends = sum(count - 1 for count in sends if count > 1)
    sent_without_send = sum(
        1
        for notification_id, count in zip(ids, sends, strict=True)
        if notification_id in sent_ids and not count
    )

    print()
    print(f"Run {run}: {len(rows)} notifications")
    print(f"  Status:            {dict(sorted(statuses.items()))}")
    print(f"  Not final (stuck): {not_final}")
    print(f"  Attempts per notification: {dict(sorted(attempts.items()))}")
    print(f"  Attempts without a recorded outcome (worker died): {open_attempts}")
    print(f"  Dead letters:      {dict(sorted(reasons.items())) or 0}  (replayed: {replayed})")
    print(f"  Unpublished outbox events: {unpublished}")
    print(f"  Providers used:    {dict(providers)}")
    print(f"  Fake provider accepted {sum(sends)} sends")
    print(
        f"  Sent more than once (duplicates): {duplicates} notifications, {extra_sends} extra sends"
    )
    print(f"  SENT but never accepted by the provider (lost): {sent_without_send}")
    return {
        "total": len(rows),
        "statuses": statuses,
        "not_final": not_final,
        "duplicates": duplicates,
        "lost": sent_without_send,
        "providers": providers,
    }


def verdict(result: dict, expect: str) -> int:
    sent = result["statuses"].get(Status.SENT, 0)
    problems = []
    if result["not_final"]:
        problems.append(f"{result['not_final']} not final")
    if result["lost"]:
        problems.append(f"{result['lost']} SENT without a send")
    if set(result["providers"]) - {"fake"}:
        problems.append("some attempts did not use the fake provider")
    if expect == "all-sent" and sent != result["total"]:
        problems.append(f"only {sent} of {result['total']} SENT")
    if expect == "all-failed" and result["statuses"].get(Status.FAILED, 0) != result["total"]:
        problems.append("not every notification FAILED")
    print()
    print(f"Result: {'OK' if not problems else 'NOT OK: ' + '; '.join(problems)}")
    return 1 if problems else 0


def run(args) -> int:
    client = get_client()
    run_id = uuid.uuid4().hex[:8]
    print(f"Run {run_id}: {args.count} standard emails at up to {args.rate}/s")

    def create(n: int) -> Notification:
        return create_notification(
            client,
            recipient=f"rel-{run_id}-{n}@example.com",
            template_name=TEMPLATE_NAME,
            context={"n": n, "run": run_id},
        )

    # One email first: stop before a whole batch reaches a real provider by mistake.
    probe = create(0)
    wait_until(lambda: NotificationAttempt.objects.filter(notification=probe).exists(), 120)
    provider = (
        NotificationAttempt.objects.filter(notification=probe)
        .values_list("provider", flat=True)
        .first()
    )
    if provider != "fake":
        sys.exit(
            f"Refusing to continue: the workers answered with provider {provider!r}, not "
            "'fake'. Start them with WORKER_EMAIL_PROVIDER=fake."
        )

    started = time.monotonic()
    interval = 1 / args.rate
    for n in range(1, args.count):
        tick = time.monotonic()
        create(n)
        pause = interval - (time.monotonic() - tick)
        if pause > 0:
            time.sleep(pause)
        if n % 200 == 0:
            print(f"  created {n} ({time.monotonic() - started:.0f} s)", flush=True)
    print(f"Created {args.count} in {time.monotonic() - started:.1f} s; waiting", flush=True)

    rows = rows_of(client, run_id)
    done = wait_until(lambda: not rows.exclude(status__in=FINAL).exists(), timeout=args.timeout)
    print(f"All final after {time.monotonic() - started:.0f} s" if done else "TIMED OUT waiting")
    return verdict(report(client, run_id), args.expect)


def show(args) -> int:
    return verdict(report(get_client(), args.run), args.expect)


def idempotency(_args) -> int:
    """Acceptance criterion 6, through the real API view: one key, two POSTs, one email."""
    client = get_client()
    http = HttpClient()
    http.credentials(HTTP_AUTHORIZATION=f"Api-Key {rotate_key(client)}")
    run_id = uuid.uuid4().hex[:8]
    body = {
        "recipient": f"rel-{run_id}-0@example.com",
        "template": TEMPLATE_NAME,
        "context": {"n": 0, "run": run_id},
    }
    headers = {"Idempotency-Key": f"order-{run_id}", "Host": "localhost"}

    first = http.post("/api/v1/notifications/", body, format="json", headers=headers)
    second = http.post("/api/v1/notifications/", body, format="json", headers=headers)
    other = {**body, "context": {"n": 1, "run": run_id}}
    conflict = http.post("/api/v1/notifications/", other, format="json", headers=headers)

    same_id = first.status_code == 202 and first.json().get("id") == second.json().get("id")
    print(f"First POST:  {first.status_code}")
    print(f"Second POST: {second.status_code} (same notification: {same_id})")
    print(f"Same key, other body: {conflict.status_code} {conflict.json()['error']['code']}")
    rows = rows_of(client, run_id)
    wait_until(lambda: not rows.exclude(status__in=FINAL).exists(), timeout=120)
    result = report(client, run_id)
    ok = (
        (first.status_code, second.status_code, conflict.status_code) == (202, 200, 409)
        and same_id
        and result["total"] == 1
        and result["duplicates"] == 0
    )
    print()
    print(f"Result: {'OK: one notification, one send' if ok else 'NOT OK'}")
    return 0 if ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    expect = {
        "choices": ["final", "all-sent", "all-failed"],
        "default": "all-sent",
        "help": "what counts as OK: every email SENT (default), every one FAILED, or just "
        "none stuck",
    }

    run_parser = commands.add_parser("run", help="create a batch, wait, report")
    run_parser.add_argument("--count", type=int, default=1000)
    run_parser.add_argument("--rate", type=float, default=50, help="emails created per second")
    run_parser.add_argument("--timeout", type=float, default=900, help="seconds to wait")
    run_parser.add_argument("--expect", **expect)
    run_parser.set_defaults(handler=run)

    report_parser = commands.add_parser("report", help="report an earlier run again")
    report_parser.add_argument("--run", required=True)
    report_parser.add_argument("--expect", **expect)
    report_parser.set_defaults(handler=show)

    commands.add_parser("idempotency", help="one Idempotency-Key, two POSTs").set_defaults(
        handler=idempotency
    )
    args = parser.parse_args()

    if not settings.DEBUG:
        sys.exit("Refusing to run: these checks are for the local development stack only.")
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
