"""Query parameters and response shape of GET /api/v1/analytics/ (no side effects)."""

from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers

from apps.core.serializers import APIDateTimeField

DEFAULT_RANGE = timedelta(days=7)
MAX_RANGE = timedelta(days=31)  # PRD FR-8.1


class AnalyticsQuerySerializer(serializers.Serializer):
    """`created_after` (inclusive) and `created_before` (exclusive), like the notification
    list's filters: ISO-8601, and a time without an offset is read as IST.

    Both are optional: the end defaults to now, the start to 7 days before the end. The range
    may span at most 31 days.
    """

    created_after = APIDateTimeField(required=False)
    created_before = APIDateTimeField(required=False)

    def validate(self, attrs: dict) -> dict:
        end = attrs.get("created_before") or timezone.now()
        start = attrs.get("created_after") or end - DEFAULT_RANGE
        if start >= end:
            raise serializers.ValidationError(
                {"created_after": ["Must be earlier than created_before."]}
            )
        if end - start > MAX_RANGE:
            raise serializers.ValidationError(
                {"created_after": [f"The range may span at most {MAX_RANGE.days} days."]}
            )
        return {"created_after": start, "created_before": end}


class _RatesSerializer(serializers.Serializer):
    sent = serializers.FloatField(allow_null=True, help_text="Accepted by the provider / total.")
    failed = serializers.FloatField(allow_null=True, help_text="FAILED / total.")


class _AvgP95Serializer(serializers.Serializer):
    avg = serializers.FloatField(allow_null=True)
    p95 = serializers.FloatField(allow_null=True)


class _LatencySerializer(serializers.Serializer):
    queue_wait_seconds = _AvgP95Serializer(help_text="QUEUED until a worker took it.")
    end_to_end_seconds = _AvgP95Serializer(help_text="Accepted until SENT.")


class _RetriesSerializer(serializers.Serializer):
    retried_notifications = serializers.IntegerField()
    extra_attempts = serializers.IntegerField()


class _DeadLettersSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    by_reason = serializers.DictField(child=serializers.IntegerField())


class AnalyticsSerializer(serializers.Serializer):
    """The summary of the calling client's notifications created in the range."""

    created_after = APIDateTimeField()
    created_before = APIDateTimeField()
    total = serializers.IntegerField()
    by_status = serializers.DictField(child=serializers.IntegerField())
    by_kind = serializers.DictField(child=serializers.IntegerField())
    rates = _RatesSerializer()
    latency = serializers.DictField(child=_LatencySerializer(), help_text="By kind.")
    retries = _RetriesSerializer()
    dead_letters = _DeadLettersSerializer()
