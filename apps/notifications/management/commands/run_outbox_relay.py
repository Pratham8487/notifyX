import logging
import signal
import threading
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import Error as DatabaseError
from django.db import close_old_connections
from redis import RedisError

from apps.core import metrics
from apps.notifications import outbox

logger = logging.getLogger(__name__)

# Longest pause between rounds while the broker or the database is down.
MAX_BACKOFF_SECONDS = 30
# How often the outbox gauges (unpublished events, lag) are refreshed.
MEASURE_INTERVAL_SECONDS = 5


class Command(BaseCommand):
    help = (
        "Run the outbox relay: publish notification tasks that are still unpublished "
        "(the broker was down, a retry is due, a row was recovered). Runs until stopped."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--once",
            action="store_true",
            help="Publish what is due now, then exit (for checks and scripts).",
        )

    def handle(self, *args, once, **options):
        """The relay loop (architecture.md §9).

        Idle: one query every OUTBOX_POLL_INTERVAL_SECONDS. A full batch: the next one at once.
        Broker or database down: wait 1, 2, 4 ... up to 30 s, then try again; nothing is lost,
        because unpublished events stay in PostgreSQL. SIGTERM or Ctrl+C: finish the current
        batch, then exit, so `docker stop` never cuts a publish in half.
        """
        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        signal.signal(signal.SIGINT, lambda *_: stop.set())

        logger.info(
            "outbox_relay_started",
            extra={
                "batch_size": settings.OUTBOX_BATCH_SIZE,
                "poll_interval_s": settings.OUTBOX_POLL_INTERVAL_SECONDS,
            },
        )
        metrics.start_metrics_server(settings.METRICS_PORT)
        failures = 0
        measured_at = 0.0
        while not stop.is_set():
            try:
                if time.monotonic() - measured_at >= MEASURE_INTERVAL_SECONDS:
                    measured_at = time.monotonic()
                    outbox.measure()  # before the batch: what was waiting, and for how long
                    self._measure_queues()
                result = outbox.relay_batch()
            except DatabaseError:
                logger.exception("outbox_relay_database_error")
                close_old_connections()  # drop a broken connection; the next round reconnects
                result = outbox.RelayResult(broker_down=True)
            except Exception:  # keep the relay alive; the batch's events come back by themselves
                logger.exception("outbox_relay_error")
                result = outbox.RelayResult(broker_down=True)

            if result.published:
                logger.info("outbox_relay_published", extra={"published": result.published})
            if once:
                break
            if result.broker_down:
                failures += 1
                stop.wait(min(MAX_BACKOFF_SECONDS, 2 ** min(failures - 1, 10)))
                continue
            failures = 0
            if result.claimed < settings.OUTBOX_BATCH_SIZE:
                stop.wait(settings.OUTBOX_POLL_INTERVAL_SECONDS)

        logger.info("outbox_relay_stopped")

    @staticmethod
    def _measure_queues() -> None:
        """Queue lengths are only a gauge: while the broker is down they keep their last
        value, and the relay's own backoff reports the outage."""
        try:
            outbox.measure_queues()
        except RedisError as exc:
            logger.warning("queue_length_unavailable", extra={"error": type(exc).__name__})
