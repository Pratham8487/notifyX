"""validate_recipient(): format, length, line breaks, spaces and normalization."""

import pytest
from django.core.exceptions import ValidationError

from apps.core.validators import MAX_EMAIL_LENGTH, validate_recipient


def _email_of_length(length: int) -> str:
    """A syntactically valid address of exactly `length` characters (local part 64)."""
    local = "a" * 64
    fixed_domain = "b" * 63 + "." + "c" * 63 + "."  # two full labels
    last_label = "e" * (length - len(local) - 1 - len(fixed_domain) - len(".com"))
    email = f"{local}@{fixed_domain}{last_label}.com"
    assert len(email) == length
    return email


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("user@example.com", "user@example.com"),
        ("  user@example.com  ", "user@example.com"),
        ("User.Name@Example.COM", "User.Name@example.com"),  # domain lowercased only
    ],
)
def test_returns_the_normalized_address(raw, expected):
    assert validate_recipient(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["", "plainaddress", "@example.com", "user@", "user@@example.com", "user@exa_mple.com"],
)
def test_rejects_malformed_addresses(raw):
    with pytest.raises(ValidationError) as excinfo:
        validate_recipient(raw)
    assert excinfo.value.code == "invalid"


@pytest.mark.parametrize(
    "raw",
    [
        "user@example.com\r\nBcc: victim@example.com",  # header injection attempt
        "user@example.com\n",
        "\nuser@example.com",
        "user@exa\rmple.com",
    ],
)
def test_rejects_line_breaks_before_anything_else(raw):
    with pytest.raises(ValidationError, match="line breaks") as excinfo:
        validate_recipient(raw)
    assert excinfo.value.code == "invalid"


def test_rejects_spaces_inside_the_address():
    with pytest.raises(ValidationError, match="spaces"):
        validate_recipient("user name@example.com")


def test_accepts_the_maximum_length():
    email = _email_of_length(MAX_EMAIL_LENGTH)
    assert validate_recipient(email) == email


def test_rejects_one_character_over_the_maximum():
    with pytest.raises(ValidationError) as excinfo:
        validate_recipient(_email_of_length(MAX_EMAIL_LENGTH + 1))
    assert excinfo.value.code == "max_length"


def test_rejects_huge_input_by_length():
    with pytest.raises(ValidationError) as excinfo:
        validate_recipient("a" * 10_000 + "@example.com")
    assert excinfo.value.code == "max_length"


def test_rejects_non_string_input():
    with pytest.raises(ValidationError):
        validate_recipient(None)  # type: ignore[arg-type]


def test_max_email_length_is_254():
    assert MAX_EMAIL_LENGTH == 254
