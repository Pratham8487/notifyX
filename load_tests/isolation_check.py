"""Phase 2 isolation check (phases.md task 2.5): do OTP emails skip the bulk backlog?

Queues 1,000 standard emails, then 10 OTP-kind emails, and measures how long the OTPs waited
in their queue while the bulk backlog was still draining. A smoke check, not a benchmark:
the numbers are noted, never claimed (formal runs are Phase 6, documentation/benchmarks.md).

Local stack only, with the worker containers on the fake provider:

    WORKER_EMAIL_PROVIDER=fake FAKE_PROVIDER_LATENCY_MS=500 \
        docker compose up -d --build worker-otp worker-bulk
    python load_tests/isolation_check.py
    docker compose up -d worker-otp worker-bulk      # back to Mailpit

It writes to the development database: a client "isolation-check" and its template (once),
and 1,010 notifications per run, to iso-<run>-<n>@example.com.
"""

import argparse
import os
import statistics
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402

from apps.clients.models import APIClient  # noqa: E402
from apps.clients.services import create_client  # noqa: E402
from apps.core.exceptions import NotFound  # noqa: E402
from apps.email_templates.services import create_template, resolve  # noqa: E402
from apps.notifications.enums import Kind, Priority, Status  # noqa: E402
from apps.notifications.models import Notification  # noqa: E402
from apps.notifications.services import create_notification, publish  # noqa: E402

CLIENT_NAME = "isolation-check"
TEMPLATE_NAME = "isolation_check"
DONE = (Status.SENT, Status.FAILED)


def get_client_and_template():
    client = APIClient.objects.filter(name=CLIENT_NAME).first()
    if client is None:
        client, _raw_key = create_client(CLIENT_NAME)  # the key is never needed or shown
    try:
        template = resolve(client, TEMPLATE_NAME)
    except NotFound:
        template = create_template(
            client,
            name=TEMPLATE_NAME,
            subject="Isolation check {{ n }}",
            text_body="Message {{ n }} of run {{ run }}.",
        )
    return client, template


def wait_until(condition, timeout: float, step: float = 0.2) -> bool:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(step)
    return True


def millis(delta) -> int:
    return round(delta.total_seconds() * 1000)


def summary(values: list[int]) -> str:
    if not values:
        return "n/a"
    return f"min {min(values)}, median {round(statistics.median(values))}, max {max(values)} ms"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bulk", type=int, default=1000, help="standard emails (default 1000)")
    parser.add_argument("--otp", type=int, default=10, help="OTP-kind emails (default 10)")
    args = parser.parse_args()

    if not settings.DEBUG:
        sys.exit("Refusing to run: this check is for the local development stack only.")

    client, template = get_client_and_template()
    run = uuid.uuid4().hex[:8]
    print(f"Run {run}: {args.bulk} standard + {args.otp} OTP-kind emails")

    started = time.monotonic()
    bulk_ids = [
        create_notification(
            client,
            recipient=f"iso-{run}-b{n}@example.com",
            template_name=TEMPLATE_NAME,
            context={"n": n, "run": run},
        ).id
        for n in range(args.bulk)
    ]
    print(f"Queued {len(bulk_ids)} standard emails in {time.monotonic() - started:.1f} s")

    bulk = Notification.objects.filter(pk__in=bulk_ids)
    waiting_before_otp = bulk.exclude(status__in=DONE).count()

    # OTP-kind rows are written directly: the OTP endpoint arrives in Phase 3.
    otp_ids = []
    for n in range(args.otp):
        row = Notification.objects.create(
            api_client=client,
            template=template,
            kind=Kind.OTP,
            priority=Priority.NORMAL,
            recipient=f"iso-{run}-o{n}@example.com",
            context={"n": n, "run": run},
        )
        publish(row.id, kind=Kind.OTP, priority=Priority.NORMAL)
        otp_ids.append(row.id)
    otps = Notification.objects.filter(pk__in=otp_ids)
    print(f"Queued {len(otp_ids)} OTP-kind emails; {waiting_before_otp} standard still waiting")

    otps_done = wait_until(lambda: otps.exclude(status__in=DONE).count() == 0, timeout=120)
    waiting_after_otp = bulk.exclude(status__in=DONE).count()
    bulk_done = wait_until(
        lambda: bulk.exclude(status__in=DONE).count() == 0, timeout=900, step=1.0
    )

    otp_rows = list(otps)
    bulk_rows = list(bulk)
    otp_wait = [
        millis(r.processing_started_at - r.queued_at) for r in otp_rows if r.processing_started_at
    ]
    otp_total = [millis(r.sent_at - r.queued_at) for r in otp_rows if r.sent_at]
    sent_bulk = [r for r in bulk_rows if r.sent_at]
    not_fake = [
        r
        for r in otp_rows + bulk_rows
        if r.provider_message_id and not r.provider_message_id.startswith("fake-")
    ]

    print()
    print(f"OTP queue wait (queued -> worker start): {summary(otp_wait)}")
    print(f"OTP queued -> sent:                      {summary(otp_total)}")
    print(f"Standard still waiting when the OTPs were done: {waiting_after_otp}")
    if sent_bulk:
        first = min(r.queued_at for r in bulk_rows)
        last = max(r.sent_at for r in sent_bulk)
        seconds = (last - first).total_seconds()
        rate = len(sent_bulk) / seconds if seconds else 0
        print(f"Standard drained: {len(sent_bulk)} sent in {seconds:.1f} s ({rate:.1f}/s)")
    failed = sum(r.status == Status.FAILED for r in otp_rows + bulk_rows)
    print(f"Failed: {failed}")
    if not otps_done or not bulk_done:
        print("WARNING: timed out before every email finished.")
    if not_fake:
        print("WARNING: some emails did not go through the fake provider; check the workers.")
    print()
    isolated = otps_done and waiting_after_otp > 0 and failed == 0
    print(
        "Result: OTPs finished while the bulk backlog was still draining."
        if isolated
        else "Result: not shown by this run (see the numbers above)."
    )
    return 0 if isolated else 1


if __name__ == "__main__":
    sys.exit(main())
