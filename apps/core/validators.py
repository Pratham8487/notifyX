"""Shared input validators."""

from django.core.exceptions import ValidationError
from django.core.validators import validate_email as django_validate_email

# RFC 5321 limit for an address in SMTP (MAIL FROM / RCPT TO).
MAX_EMAIL_LENGTH = 254


def validate_recipient(email: str) -> str:
    """Validate a recipient address and return it normalized.

    Checks, in order: line breaks (header injection), length, spaces, then Django's format
    check. Normalization strips surrounding whitespace and lowercases only the domain; the
    local part can be case-sensitive. Never logs the address: recipients are personal data
    (rules.md §8).

    Raises django.core.exceptions.ValidationError (codes "invalid" or "max_length").
    """
    if not isinstance(email, str):
        raise ValidationError("Email must be a string.", code="invalid")
    if "\r" in email or "\n" in email:
        raise ValidationError("Email must not contain line breaks.", code="invalid")

    email = email.strip()
    if len(email) > MAX_EMAIL_LENGTH:
        raise ValidationError(
            f"Email must be at most {MAX_EMAIL_LENGTH} characters.", code="max_length"
        )
    if " " in email:
        raise ValidationError("Email must not contain spaces.", code="invalid")

    django_validate_email(email)  # raises ValidationError("Enter a valid email address.")

    local_part, _, domain = email.rpartition("@")
    return f"{local_part}@{domain.lower()}"
