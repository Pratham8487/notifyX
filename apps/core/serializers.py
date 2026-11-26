"""Serializer building blocks shared by the APIs.

API timestamps are ISO-8601 in the project time zone, TIME_ZONE = Asia/Kolkata (IST), and
always carry the offset: "2026-11-26T15:30:00+05:30" (architecture.md §10). The offset makes
every value unambiguous, so clients can still convert to any zone.
"""

from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models
from rest_framework import serializers


def api_time_zone() -> ZoneInfo:
    """The zone API timestamps are written in, and read in when they have no offset."""
    return ZoneInfo(settings.TIME_ZONE)


class APIDateTimeField(serializers.DateTimeField):
    """Always formats in api_time_zone().

    DRF's plain DateTimeField follows whichever zone is active (timezone.activate), so
    pinning it here keeps the API format fixed even if code activates another zone.
    """

    def __init__(self, **kwargs):
        kwargs.setdefault("default_timezone", api_time_zone())
        super().__init__(**kwargs)


class APIModelSerializer(serializers.ModelSerializer):
    """A ModelSerializer whose model DateTimeFields use APIDateTimeField."""

    serializer_field_mapping = {
        **serializers.ModelSerializer.serializer_field_mapping,
        models.DateTimeField: APIDateTimeField,
    }
