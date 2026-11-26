"""Filters for GET /api/v1/notifications/ (PRD FR-2.5).

    ?status=SENT            a status, any case
    ?kind=OTP               a kind, any case
    ?recipient=a@b.com      exact match after the same normalization as on create
                            (the domain is lowercased; the local part is case-sensitive)
    ?created_after=<time>   created_at >= time
    ?created_before=<time>  created_at <  time

Times are ISO-8601; a time without an offset is read as IST, like the timestamps the API
returns (architecture.md §10). An invalid value gives 400 validation_error naming the
parameter. The queryset is already limited to the calling client, so a filter can never
reach another client's rows.
"""

import django_filters
from django import forms
from django.core.exceptions import ValidationError
from django.utils.dateparse import parse_datetime

from apps.core.serializers import api_time_zone
from apps.core.validators import validate_recipient
from apps.notifications.enums import Kind, Status
from apps.notifications.models import Notification


class _UpperCaseChoiceField(django_filters.fields.ChoiceField):
    def to_python(self, value):
        return super().to_python(value).upper()


class UpperCaseChoiceFilter(django_filters.ChoiceFilter):
    """A choice filter for the UPPERCASE enums that also accepts lowercase input."""

    field_class = _UpperCaseChoiceField


class _RecipientField(forms.CharField):
    def clean(self, value):
        value = super().clean(value)
        return validate_recipient(value) if value else value


class RecipientFilter(django_filters.CharFilter):
    field_class = _RecipientField


class _APIDateTimeField(forms.DateTimeField):
    def to_python(self, value):
        if value in self.empty_values:
            return None
        try:
            parsed = parse_datetime(str(value).strip())
        except ValueError:  # well-formed but impossible, e.g. month 13
            parsed = None
        if parsed is None:
            raise ValidationError(self.error_messages["invalid"], code="invalid")
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=api_time_zone())


class APIDateTimeFilter(django_filters.Filter):
    """ISO-8601 date-time; a value without an offset is read as IST (api_time_zone())."""

    field_class = _APIDateTimeField


class NotificationFilter(django_filters.FilterSet):
    status = UpperCaseChoiceFilter(choices=Status.choices)
    kind = UpperCaseChoiceFilter(choices=Kind.choices)
    recipient = RecipientFilter()
    created_after = APIDateTimeFilter(field_name="created_at", lookup_expr="gte")
    created_before = APIDateTimeFilter(field_name="created_at", lookup_expr="lt")

    class Meta:
        model = Notification
        fields = ["status", "kind", "recipient", "created_after", "created_before"]
