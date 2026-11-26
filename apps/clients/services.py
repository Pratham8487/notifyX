"""API clients: key generation, lookup, rotation and deactivation (rules.md §9).

Keys look like `nx_<prefix>_<secret>`: an 8-character hex prefix (stored, for lookup) and a
256-bit random secret. Only the SHA-256 of the whole key is stored. Because keys are
high-entropy, a fast hash is appropriate (architecture.md decision D10). Raw keys are returned
to the caller once and never logged.
"""

import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.db.models.functions import Now

from apps.clients.models import APIClient
from apps.core.validators import validate_recipient

KEY_PREFIX_LENGTH = 8
_SECRET_BYTES = 32  # secrets.token_urlsafe(32) gives 43 URL-safe characters
_KEY_FORMAT = re.compile(r"nx_([0-9a-f]{8})_[A-Za-z0-9_-]{43}")
NAME_MAX_LENGTH = APIClient._meta.get_field("name").max_length

# last_used_at is written at most this often per client (architecture.md §7).
LAST_USED_RESOLUTION = timedelta(minutes=1)


def hash_api_key(raw_key: str) -> str:
    """Return the SHA-256 hex digest of a key. No side effects."""
    return hashlib.sha256(raw_key.encode()).hexdigest()


def generate_api_key() -> tuple[str, str, str]:
    """Return (raw_key, prefix, key_hash) for a brand-new key. No side effects."""
    prefix = secrets.token_hex(KEY_PREFIX_LENGTH // 2)
    raw_key = f"nx_{prefix}_{secrets.token_urlsafe(_SECRET_BYTES)}"
    return raw_key, prefix, hash_api_key(raw_key)


def create_client(name: str, *, from_email: str = "") -> tuple[APIClient, str]:
    """Create an active client and return (client, raw_key).

    Side effect: one INSERT. The raw key is not stored anywhere.
    Raises ValidationError for a blank, too long or duplicate name, or an invalid from_email.
    """
    name = name.strip()
    if not name:
        raise ValidationError("Name must not be blank.", code="blank")
    if len(name) > NAME_MAX_LENGTH:
        raise ValidationError(
            f"Name must be at most {NAME_MAX_LENGTH} characters.", code="max_length"
        )
    if APIClient.objects.filter(name=name).exists():
        raise ValidationError(f"A client named '{name}' already exists.", code="unique")
    if from_email:
        from_email = validate_recipient(from_email)

    raw_key, prefix, key_hash = generate_api_key()
    client = APIClient.objects.create(
        name=name, key_prefix=prefix, key_hash=key_hash, from_email=from_email
    )
    return client, raw_key


def get_client_for_key(raw_key: str) -> APIClient | None:
    """Return the active client that owns raw_key, or None.

    Read-only. Malformed keys are rejected before any query; hashes are compared in constant
    time with hmac.compare_digest.
    """
    match = _KEY_FORMAT.fullmatch(raw_key or "")
    if match is None:
        return None
    key_hash = hash_api_key(raw_key)
    for client in APIClient.objects.filter(key_prefix=match.group(1), is_active=True):
        if hmac.compare_digest(client.key_hash, key_hash):
            return client
    return None


def rotate_key(client: APIClient) -> str:
    """Give the client a new key and return it; the old key stops working immediately.

    Side effect: one UPDATE.
    """
    raw_key, prefix, key_hash = generate_api_key()
    client.key_prefix = prefix
    client.key_hash = key_hash
    client.save(update_fields=["key_prefix", "key_hash", "updated_at"])
    return raw_key


def deactivate(client: APIClient) -> None:
    """Deactivate the client; its key gets 401 from now on. Side effect: one UPDATE.

    Clients are deactivated, never deleted, so their notifications keep their owner.
    """
    client.is_active = False
    client.save(update_fields=["is_active", "updated_at"])


def touch_last_used(client: APIClient) -> None:
    """Record that the client used its key.

    Side effect: at most one conditional UPDATE per client per minute, using the database
    clock, so busy clients don't write on every request.
    """
    APIClient.objects.filter(pk=client.pk).filter(
        Q(last_used_at__isnull=True) | Q(last_used_at__lt=Now() - LAST_USED_RESOLUTION)
    ).update(last_used_at=Now())
