from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel, UUIDModel
from apps.core.validators import MAX_EMAIL_LENGTH
from apps.notifications.enums import Kind, Priority, Status


class Notification(UUIDModel, TimeStampedModel):
    """One email a client asked NotifyX to send, and its delivery state (architecture.md §7).

    `template` pins the exact template version, so a later version never changes an existing
    notification (PRD FR-3.4). The status changes only through services.transition(), which
    also writes the lifecycle timestamps with the database clock.

    An OTP notification also carries its challenge ID and expiry, never the code (FR-4.2).
    Columns for later phases arrive with them: idempotency_key and request_fingerprint
    (Phase 4), delivered_at (Phase 5).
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
        ]

    def __str__(self) -> str:
        # No recipient: model strings end up in logs and admin history.
        return f"Notification {self.id} ({self.status})"
