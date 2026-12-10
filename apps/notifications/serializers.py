"""Input validation and output shape for the notification API (no side effects; rules.md §4)."""

import json
from typing import Any

from rest_framework import serializers

from apps.core import validators
from apps.core.serializers import APIModelSerializer
from apps.email_templates.models import EmailTemplate
from apps.notifications.enums import Priority
from apps.notifications.models import (
    IDEMPOTENCY_KEY_MAX_LENGTH,
    Notification,
    NotificationAttempt,
)

# Input limit (rules.md §9): `context` is at most 32 KB of compact UTF-8 JSON.
MAX_CONTEXT_BYTES = 32 * 1024
TEMPLATE_NAME_LENGTH = EmailTemplate._meta.get_field("name").max_length


class NotificationCreateSerializer(serializers.Serializer):
    """Body of POST /api/v1/notifications/.

    There is no `kind`: this endpoint always creates STANDARD notifications. OTP emails come
    only from the OTP endpoint (Phase 3), so client input can never reach the OTP queue.
    """

    # Not trimmed here: validate_recipient() rejects CR/LF anywhere, then strips.
    recipient = serializers.CharField(trim_whitespace=False)
    template = serializers.SlugField(max_length=TEMPLATE_NAME_LENGTH)
    priority = serializers.CharField(required=False, default=Priority.NORMAL)
    context = serializers.JSONField(required=False, default=dict)

    def validate_recipient(self, value: str) -> str:
        return validators.validate_recipient(value)

    def validate_priority(self, value: str) -> str:
        normalized = value.upper()
        if normalized not in Priority.values:
            raise serializers.ValidationError("Must be high, normal or low.")
        return normalized

    def validate_context(self, value: Any) -> dict[str, Any]:
        if not isinstance(value, dict):
            raise serializers.ValidationError("Must be a JSON object.")
        if _contains_nul(value):
            # PostgreSQL JSONB can't store U+0000; without this the INSERT fails with a 500.
            raise serializers.ValidationError("Must not contain NUL (\\u0000) characters.")
        size = len(json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode())
        if size > MAX_CONTEXT_BYTES:
            raise serializers.ValidationError(
                f"Must be at most {MAX_CONTEXT_BYTES // 1024} KB of JSON."
            )
        return value


class IdempotencyKeySerializer(serializers.Serializer):
    """The optional `Idempotency-Key` request header of POST (PRD FR-2.3)."""

    idempotency_key = serializers.RegexField(
        # Visible ASCII only: the key is an opaque token, compared byte for byte.
        r"^[\x21-\x7e]+$",
        max_length=IDEMPOTENCY_KEY_MAX_LENGTH,
        error_messages={"invalid": "Must be 1 to 255 visible ASCII characters, without spaces."},
    )


class NotificationAcceptedSerializer(APIModelSerializer):
    """The response to POST (architecture.md §10): 202 when the notification was created, 200
    when an Idempotency-Key returned the one created before."""

    class Meta:
        model = Notification
        fields = ["id", "status", "kind", "created_at"]
        read_only_fields = fields


class _BlankAsNullField(serializers.CharField):
    def to_representation(self, value: str) -> str | None:
        return value or None


class NotificationSerializer(APIModelSerializer):
    """GET detail and list items (PRD FR-2.4).

    `context` is never echoed: it can hold personal data, and the client already has it.
    """

    template = serializers.CharField(source="template.name", read_only=True)
    template_version = serializers.IntegerField(source="template.version", read_only=True)
    last_error_code = _BlankAsNullField(read_only=True)

    class Meta:
        model = Notification
        fields = [
            "id",
            "status",
            "kind",
            "priority",
            "recipient",
            "template",
            "template_version",
            "attempt_count",
            "last_error_code",
            "provider_message_id",
            "created_at",
            "queued_at",
            "processing_started_at",
            "sent_at",
            "failed_at",
        ]
        read_only_fields = fields


class NotificationAttemptSerializer(APIModelSerializer):
    """One send attempt inside the notification detail (PRD FR-6.5).

    `outcome` is null while the send runs, and stays null if its worker died before recording
    a result. `error_code` is a short code, never the provider's reply.
    """

    outcome = _BlankAsNullField(read_only=True)
    error_code = _BlankAsNullField(read_only=True)

    class Meta:
        model = NotificationAttempt
        fields = [
            "attempt_number",
            "provider",
            "outcome",
            "error_code",
            "duration_ms",
            "started_at",
            "finished_at",
        ]
        read_only_fields = fields


class NotificationDetailSerializer(NotificationSerializer):
    """GET detail: the list item's fields plus every send attempt, oldest first."""

    attempts = NotificationAttemptSerializer(many=True, read_only=True)

    class Meta(NotificationSerializer.Meta):
        fields = [*NotificationSerializer.Meta.fields, "attempts"]
        read_only_fields = fields


def _contains_nul(value: Any) -> bool:
    """True if any key or string inside `value` contains U+0000. Iterative: no recursion."""
    pending = [value]
    while pending:
        item = pending.pop()
        if isinstance(item, str):
            if "\x00" in item:
                return True
        elif isinstance(item, dict):
            pending.extend(item.keys())
            pending.extend(item.values())
        elif isinstance(item, list):
            pending.extend(item)
    return False
