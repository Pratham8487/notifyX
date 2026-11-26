"""Input validation and output shape for the template API (no side effects; rules.md §4)."""

from rest_framework import serializers

from apps.core.serializers import APIModelSerializer
from apps.email_templates.models import EmailTemplate

# Input limits (rules.md §9): bodies at most 256 KB of UTF-8; one-line subject.
MAX_BODY_BYTES = 256 * 1024
MAX_SUBJECT_LENGTH = EmailTemplate._meta.get_field("subject").max_length


class EmailTemplateSerializer(APIModelSerializer):
    """What clients see. The owning client is implied by the API key, so it is not shown."""

    class Meta:
        model = EmailTemplate
        fields = [
            "id",
            "name",
            "version",
            "subject",
            "html_body",
            "text_body",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields


class TemplateContentSerializer(serializers.Serializer):
    """Body of PUT /api/v1/templates/{name}/ (a full new version)."""

    subject = serializers.CharField(max_length=MAX_SUBJECT_LENGTH)
    html_body = serializers.CharField(
        required=False, allow_blank=True, default="", trim_whitespace=False
    )
    text_body = serializers.CharField(
        required=False, allow_blank=True, default="", trim_whitespace=False
    )

    def validate_subject(self, value: str) -> str:
        if "\r" in value or "\n" in value:
            raise serializers.ValidationError("The subject must be a single line.")
        return value

    def validate_html_body(self, value: str) -> str:
        return _check_body_size(value)

    def validate_text_body(self, value: str) -> str:
        return _check_body_size(value)

    def validate(self, attrs: dict) -> dict:
        if not attrs.get("html_body") and not attrs.get("text_body"):
            raise serializers.ValidationError("Provide an html_body, a text_body or both.")
        return attrs


class TemplateCreateSerializer(TemplateContentSerializer):
    """Body of POST /api/v1/templates/."""

    name = serializers.SlugField(max_length=EmailTemplate._meta.get_field("name").max_length)


def _check_body_size(value: str) -> str:
    if len(value.encode()) > MAX_BODY_BYTES:
        raise serializers.ValidationError(f"Must be at most {MAX_BODY_BYTES // 1024} KB.")
    return value
