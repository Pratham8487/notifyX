"""Input validation and output shape for the OTP API (no side effects; rules.md §4)."""

from django.conf import settings
from rest_framework import serializers

from apps.core import validators
from apps.core.serializers import APIDateTimeField
from apps.otp.services import OTP_LENGTH


class OtpSendSerializer(serializers.Serializer):
    """Body of POST /api/v1/otp/send/."""

    # Not trimmed here: validate_recipient() rejects CR/LF anywhere, then strips.
    recipient = serializers.CharField(trim_whitespace=False)
    purpose = serializers.CharField(
        max_length=50, help_text="One of the configured purposes, e.g. login."
    )

    def validate_recipient(self, value: str) -> str:
        return validators.validate_recipient(value)

    def validate_purpose(self, value: str) -> str:
        # Read per request (not as ChoiceField choices) so OTP_PURPOSES is the one source.
        if value not in settings.OTP_PURPOSES:
            raise serializers.ValidationError(
                f"Must be one of: {', '.join(settings.OTP_PURPOSES)}."
            )
        return value


class OtpSentSerializer(serializers.Serializer):
    """The 202 response: IDs and expiry, never the code (FR-4.1)."""

    challenge_id = serializers.UUIDField(read_only=True)
    notification_id = serializers.UUIDField(read_only=True)
    expires_at = APIDateTimeField(read_only=True)


class OtpVerifySerializer(serializers.Serializer):
    """Body of POST /api/v1/otp/verify/. A malformed code is a 400 that costs no attempt."""

    challenge_id = serializers.UUIDField()
    code = serializers.RegexField(
        rf"^\d{{{OTP_LENGTH}}}$",
        max_length=OTP_LENGTH,
        error_messages={"invalid": f"Must be {OTP_LENGTH} digits."},
    )


class OtpVerifiedSerializer(serializers.Serializer):
    verified = serializers.BooleanField(read_only=True)
