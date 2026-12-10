"""Prometheus metrics (architecture.md §14; PRD FR-8.3). Every name starts with `notifyx_`.

The functions below are the only way the rest of the code records a metric, so labels stay
consistent and bounded: kinds, queues, providers, outcomes and error codes, never an ID or an
address.

Processes. The API serves `/metrics` itself (django-prometheus, which adds the HTTP and
database metrics). Each worker container and the outbox relay serve their own on METRICS_PORT.
A Celery worker is several processes, so in the containers prometheus_client runs in
multiprocess mode: PROMETHEUS_MULTIPROC_DIR is set (docker-compose.yml), every process writes
its values to files there, and the endpoint adds them up. Without that variable (a native
`runserver`, the tests) the ordinary in-memory registry is used.

HTTP request metrics come from django-prometheus, task counts and worker state from the
celery-exporter container. Queue lengths are measured here (notifyx_queue_length): the
exporter reads only a queue's first Redis list, and so misses the messages of the other
priorities.
"""

import os

from prometheus_client import (
    REGISTRY,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    multiprocess,
    start_http_server,
)

MULTIPROCESS = bool(os.environ.get("PROMETHEUS_MULTIPROC_DIR"))

# Seconds. Wide enough for a send (tens of milliseconds) and for a backlog (minutes).
LATENCY_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600, 1800, 3600)
SEND_BUCKETS = (0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30)

NOTIFICATIONS_CREATED = Counter(
    "notifyx_notifications_created_total", "Notifications accepted.", ["kind", "priority"]
)
EMAIL_SEND = Counter(
    "notifyx_email_send_total",
    "Send attempts by how they ended.",
    ["kind", "provider", "outcome"],
)
EMAIL_SEND_DURATION = Histogram(
    "notifyx_email_send_duration_seconds",
    "Time one provider call took.",
    ["provider"],
    buckets=SEND_BUCKETS,
)
QUEUE_WAIT = Histogram(
    "notifyx_queue_wait_seconds",
    "Time from QUEUED until a worker claimed the notification.",
    ["queue"],
    buckets=LATENCY_BUCKETS,
)
END_TO_END = Histogram(
    "notifyx_end_to_end_seconds",
    "Time from accepted until SENT.",
    ["kind"],
    buckets=LATENCY_BUCKETS,
)
RETRIES = Counter("notifyx_retries_total", "Sends scheduled for another try.", ["kind", "reason"])
DEAD_LETTERS = Counter(
    "notifyx_dead_letters_total", "Notifications dead-lettered.", ["kind", "reason"]
)
OTP_VERIFICATIONS = Counter(
    "notifyx_otp_verifications_total", "OTP verification attempts.", ["result"]
)
# Set by the one relay process, so the latest value is the truth.
OUTBOX_UNPUBLISHED = Gauge(
    "notifyx_outbox_unpublished",
    "Outbox events that are due and not yet published.",
    multiprocess_mode="mostrecent",
)
OUTBOX_LAG = Gauge(
    "notifyx_outbox_lag_seconds",
    "Age of the oldest due, unpublished outbox event (0 when there is none).",
    multiprocess_mode="mostrecent",
)


QUEUE_LENGTH = Gauge(
    "notifyx_queue_length",
    "Task messages waiting in a Celery queue, all priorities together.",
    ["queue"],
    multiprocess_mode="mostrecent",
)


def initialize(*, queues: list[str], kinds: list[str], priorities: list[str]) -> None:
    """Create the series every process will use, at 0, when it starts.

    A series that first appears with a value already on it has no earlier sample, so
    Prometheus's rate() cannot see that first burst (ten OTPs after a quiet start would be
    invisible). Called by NotificationsConfig.ready() with the real queues and enums.
    """
    for queue in queues:
        QUEUE_WAIT.labels(queue=queue)
    for kind in kinds:
        END_TO_END.labels(kind=kind)
        for priority in priorities:
            NOTIFICATIONS_CREATED.labels(kind=kind, priority=priority)
    for result in ("verified", "invalid", "expired", "attempts_exceeded"):
        OTP_VERIFICATIONS.labels(result=result)


def notification_created(*, kind: str, priority: str) -> None:
    NOTIFICATIONS_CREATED.labels(kind=kind, priority=priority).inc()


def queue_waited(*, queue: str, seconds: float) -> None:
    QUEUE_WAIT.labels(queue=queue).observe(max(0.0, seconds))


def send_finished(*, kind: str, provider: str, outcome: str, duration_ms: int | None) -> None:
    """One attempt ended. `outcome` is an AttemptOutcome value; the label is its lower case."""
    EMAIL_SEND.labels(kind=kind, provider=provider, outcome=str(outcome).lower()).inc()
    if duration_ms is not None:
        EMAIL_SEND_DURATION.labels(provider=provider).observe(duration_ms / 1000)


def sent_end_to_end(*, kind: str, seconds: float) -> None:
    END_TO_END.labels(kind=kind).observe(max(0.0, seconds))


def retry_scheduled(*, kind: str, reason: str) -> None:
    RETRIES.labels(kind=kind, reason=reason).inc()


def dead_lettered(*, kind: str, reason: str) -> None:
    DEAD_LETTERS.labels(kind=kind, reason=str(reason).lower()).inc()


def otp_verification(result: str) -> None:
    """`result` is verified, invalid, expired or attempts_exceeded."""
    OTP_VERIFICATIONS.labels(result=result).inc()


def outbox_measured(*, unpublished: int, lag_seconds: float) -> None:
    OUTBOX_UNPUBLISHED.set(unpublished)
    OUTBOX_LAG.set(max(0.0, lag_seconds))


def queue_measured(*, queue: str, length: int) -> None:
    QUEUE_LENGTH.labels(queue=queue).set(length)


def exposition_registry() -> CollectorRegistry:
    """The registry an endpoint serves: all processes' files in multiprocess mode, else the
    default in-memory one."""
    if not MULTIPROCESS:
        return REGISTRY
    registry = CollectorRegistry()
    multiprocess.MultiProcessCollector(registry)
    return registry


def start_metrics_server(port: int) -> None:
    """Serve this process group's metrics on `port` (0 turns it off). Starts a daemon thread;
    plain HTTP for Prometheus inside the compose network, never published to the host."""
    if port > 0:
        start_http_server(port, registry=exposition_registry())


def process_exited(pid: int, **_signal: object) -> None:
    """Celery worker_process_shutdown: let multiprocess mode drop the dead process's live
    gauges."""
    if MULTIPROCESS:
        multiprocess.mark_process_dead(pid)
