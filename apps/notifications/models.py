from django.db import models
from django.db.models import Q
from django.db.models.functions import Now

from apps.core.models import TimeStampedModel, UUIDModel
from apps.core.validators import MAX_EMAIL_LENGTH
from apps.notifications.enums import AttemptOutcome, DeadLetterReason, Kind, Priority, Status

IDEMPOTENCY_KEY_MAX_LENGTH = 255


class Notification(UUIDModel, TimeStampedModel):
    """One email a client asked NotifyX to send, and its delivery state (architecture.md §7).

    `template` pins the exact template version, so a later version never changes an existing
    notification (PRD FR-3.4). The status changes only through services.transition(), which
    also writes the lifecycle timestamps with the database clock.

    An OTP notification also carries its challenge ID and expiry, never the code (FR-4.2).
    delivered_at arrives in Phase 5.
    """

    # PROTECT: clients are deactivated, never deleted, and template versions are immutable,
    # so a notification's history can't silently disappear.
    api_client = models.ForeignKey(
        "clients.APIClient",
        on_delete=models.PROTECT,
        related_name="notifications",
        db_index=False,  # every composite index below starts with api_client
    )
    template = models.ForeignKey(
        "email_templates.EmailTemplate",
        on_delete=models.PROTECT,
        related_name="notifications",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.STANDARD)
    priority = models.CharField(max_length=10, choices=Priority.choices, default=Priority.NORMAL)
    recipient = models.EmailField(max_length=MAX_EMAIL_LENGTH)
    # At most 32 KB (checked by the API). Never contains OTP codes, never logged.
    context = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)

    # OTP only (Phase 3): the Redis challenge this email delivers, and when its code expires.
    otp_challenge_id = models.UUIDField(null=True, blank=True, editable=False)
    expires_at = models.DateTimeField(null=True, blank=True, editable=False)

    # Set only when the client sent an Idempotency-Key header (Phase 4, FR-2.3): the key, and
    # the SHA-256 of the request body it first came with. Unique per client. NULL, not "",
    # means "no key" (architecture.md §7), as for provider_message_id below.
    idempotency_key = models.CharField(  # noqa: DJ001
        max_length=IDEMPOTENCY_KEY_MAX_LENGTH, null=True, blank=True, editable=False
    )
    request_fingerprint = models.CharField(  # noqa: DJ001
        max_length=64, null=True, blank=True, editable=False
    )

    # NULL until the provider accepts the email. Unique, so a webhook maps to one notification.
    provider_message_id = models.CharField(max_length=255, null=True, blank=True, unique=True)
    attempt_count = models.PositiveIntegerField(default=0)
    last_error_code = models.CharField(max_length=100, blank=True, default="")  # sanitized, no PII

    queued_at = models.DateTimeField(null=True, blank=True)
    processing_started_at = models.DateTimeField(null=True, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            # The list endpoint: newest first, alone or with one filter (rules.md §5).
            models.Index(fields=["api_client", "-created_at"], name="notif_client_created_idx"),
            models.Index(
                fields=["api_client", "status", "-created_at"], name="notif_client_status_idx"
            ),
            models.Index(
                fields=["api_client", "kind", "-created_at"], name="notif_client_kind_idx"
            ),
            models.Index(
                fields=["api_client", "recipient", "-created_at"],
                name="notif_client_recipient_idx",
            ),
            # Stale-lease recovery (Phase 4): PROCESSING rows whose worker died.
            models.Index(fields=["status", "processing_started_at"], name="notif_status_lease_idx"),
            # The same recovery task: QUEUED rows whose task was lost with a killed worker.
            models.Index(fields=["status", "queued_at"], name="notif_status_queued_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=Status.values), name="notification_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(kind__in=Kind.values), name="notification_kind_valid"
            ),
            models.CheckConstraint(
                condition=Q(priority__in=Priority.values), name="notification_priority_valid"
            ),
            # A standard email never carries OTP fields.
            models.CheckConstraint(
                condition=Q(kind=Kind.OTP)
                | Q(otp_challenge_id__isnull=True, expires_at__isnull=True),
                name="notification_otp_fields_only_for_otp",
            ),
            # One notification per client and Idempotency-Key; also the index of its lookup.
            models.UniqueConstraint(
                fields=["api_client", "idempotency_key"],
                condition=Q(idempotency_key__isnull=False),
                name="notification_idempotency_key_unique",
            ),
            # The key and its fingerprint are set together or not at all.
            models.CheckConstraint(
                condition=Q(idempotency_key__isnull=True, request_fingerprint__isnull=True)
                | Q(idempotency_key__isnull=False, request_fingerprint__isnull=False),
                name="notification_idempotency_fields_together",
            ),
        ]

    def __str__(self) -> str:
        # No recipient: model strings end up in logs and admin history.
        return f"Notification {self.id} ({self.status})"


class NotificationAttempt(models.Model):
    """One try at sending a notification (architecture.md §7; PRD FR-6.5).

    Written when a worker claims the notification, in the claim's transaction, and closed when
    the send ends. A row without an outcome is a send that is running, or one whose worker died:
    the email may or may not have gone out, which is how a duplicate send is traced.
    """

    notification = models.ForeignKey(
        Notification, on_delete=models.CASCADE, related_name="attempts"
    )
    attempt_number = models.PositiveIntegerField()  # Notification.attempt_count at the claim
    provider = models.CharField(max_length=20)  # smtp, fake, console
    outcome = models.CharField(
        max_length=20, choices=AttemptOutcome.choices, blank=True, default=""
    )
    # NULL unless the provider accepted the email, like Notification.provider_message_id.
    provider_message_id = models.CharField(max_length=255, null=True, blank=True)  # noqa: DJ001
    # Sanitized: a short code and a fixed message, never the provider's reply or personal data.
    error_code = models.CharField(max_length=100, blank=True, default="")
    error_message = models.TextField(blank=True, default="")
    started_at = models.DateTimeField(db_default=Now(), editable=False)
    finished_at = models.DateTimeField(null=True, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)  # the provider call only

    class Meta:
        ordering = ["notification_id", "attempt_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "attempt_number"], name="attempt_number_unique"
            ),
            models.CheckConstraint(
                condition=Q(outcome__in=["", *AttemptOutcome.values]), name="attempt_outcome_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"Attempt {self.attempt_number} of {self.notification_id} ({self.outcome or 'open'})"


class OutboxEvent(models.Model):
    """A task that must reach the broker (architecture.md §7, decision D3; PRD FR-6.4).

    Written in the same transaction as the change it belongs to, so the two can't be separated
    by a broker outage: the API publishes it right after the commit, and the relay publishes
    whatever is still unpublished (outbox.py). The big integer ID is the publish order.
    """

    event_type = models.CharField(max_length=50, default="notification.dispatch")
    aggregate_id = models.UUIDField(db_index=True)  # the notification
    task_name = models.CharField(max_length=100)
    queue = models.CharField(max_length=50)
    priority = models.PositiveSmallIntegerField(null=True, blank=True)  # bulk queue only
    payload = models.JSONField(default=dict)  # IDs only, never secrets or personal data
    # Not before this time: a retry's wait, a failed publish's backoff, or a publisher's claim.
    available_at = models.DateTimeField(db_default=Now())
    published_at = models.DateTimeField(null=True, blank=True)
    publish_attempts = models.PositiveIntegerField(default=0)
    last_error = models.TextField(blank=True, default="")  # an exception class name
    created_at = models.DateTimeField(db_default=Now(), editable=False)

    class Meta:
        ordering = ["id"]
        indexes = [
            # The relay's query: unpublished events in ID order. Stays small.
            models.Index(
                fields=["id"],
                condition=Q(published_at__isnull=True),
                name="outbox_unpublished_idx",
            ),
            # prune_outbox: published events older than the retention.
            models.Index(
                fields=["published_at"],
                condition=Q(published_at__isnull=False),
                name="outbox_published_idx",
            ),
        ]

    def __str__(self) -> str:
        state = "published" if self.published_at else "unpublished"
        return f"OutboxEvent {self.id} for {self.aggregate_id} ({state})"


class DeadLetter(TimeStampedModel):
    """A notification that failed for good after retries, or on an unexpected error
    (architecture.md §7, decision D8; PRD FR-6.3). An operator can replay it; the row stays as
    history, with the number of replays. OTP notifications are never replayed.
    """

    notification = models.OneToOneField(
        Notification, on_delete=models.CASCADE, related_name="dead_letter"
    )
    reason = models.CharField(max_length=30, choices=DeadLetterReason.choices)
    last_error = models.TextField(blank=True, default="")  # sanitized summary: code and message
    replay_count = models.PositiveIntegerField(default=0)
    last_replayed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["reason", "-created_at"], name="deadletter_reason_idx")]
        constraints = [
            models.CheckConstraint(
                condition=Q(reason__in=DeadLetterReason.values), name="deadletter_reason_valid"
            ),
        ]

    def __str__(self) -> str:
        return f"DeadLetter for {self.notification_id} ({self.reason})"
