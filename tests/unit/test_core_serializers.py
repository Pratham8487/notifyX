"""apps.core.serializers: API timestamps are always IST (Asia/Kolkata, +05:30)."""

import datetime as dt

from django.utils import timezone
from rest_framework import serializers

from apps.core.serializers import APIDateTimeField, APIModelSerializer
from apps.email_templates.models import EmailTemplate

MOMENT = dt.datetime(2026, 11, 26, 10, 0, tzinfo=dt.UTC)


def test_formats_in_ist_with_the_offset():
    assert APIDateTimeField().to_representation(MOMENT) == "2026-11-26T15:30:00+05:30"


def test_stays_ist_when_another_time_zone_is_active():
    """DRF's plain DateTimeField would follow the active zone; the API field never does."""
    with timezone.override("UTC"):
        assert serializers.DateTimeField().to_representation(MOMENT) == "2026-11-26T10:00:00Z"
        assert APIDateTimeField().to_representation(MOMENT) == "2026-11-26T15:30:00+05:30"


def test_null_stays_null():
    assert APIDateTimeField().to_representation(None) is None


def test_model_serializers_use_the_api_field_for_datetimes():
    class Serializer(APIModelSerializer):
        class Meta:
            model = EmailTemplate
            fields = ["created_at"]

    field = Serializer().fields["created_at"]
    assert isinstance(field, APIDateTimeField)
    with timezone.override("UTC"):
        data = Serializer(EmailTemplate(created_at=MOMENT)).data
    assert data["created_at"] == "2026-11-26T15:30:00+05:30"
