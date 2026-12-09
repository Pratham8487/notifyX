"""Small crypto helpers on vetted primitives (rules.md §9; architecture.md §8, §11).

stdlib hmac/hashlib for keyed hashes and constant-time comparison, `cryptography`'s Fernet
(AES-128-CBC + HMAC-SHA256, authenticated) for values that must be read back. No hand-rolled
crypto. Nothing here logs or stores its inputs.
"""

import hashlib
import hmac
from functools import cache

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings

# Length of a recipient hash in Redis key names (architecture.md §8): 128 bits is plenty to
# avoid collisions and keeps keys short.
RECIPIENT_HASH_LENGTH = 32


class DecryptionError(Exception):
    """A token was not made with this key, or was altered. Carries no detail on purpose."""


def hmac_sha256_hex(key: str, message: str) -> str:
    """HMAC-SHA256 of `message` under `key`, as 64 hex characters. Pure function."""
    return hmac.new(key.encode(), message.encode(), hashlib.sha256).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    """Compare two secrets in time that doesn't depend on where they first differ."""
    return hmac.compare_digest(left.encode(), right.encode())


def recipient_hash(email: str) -> str:
    """Stable, keyed pseudonym of an email address, for Redis key names.

    HMAC-SHA256(OTP_HASH_SECRET, lowercase(email)) truncated to 32 hex characters, so key
    names never contain the address and can't be reversed without the secret.
    """
    return hmac_sha256_hex(settings.OTP_HASH_SECRET, email.lower())[:RECIPIENT_HASH_LENGTH]


def encrypt(plaintext: str) -> str:
    """Encrypt with OTP_ENCRYPTION_KEY. The token is URL-safe ASCII and embeds its time."""
    return _fernet(settings.OTP_ENCRYPTION_KEY).encrypt(plaintext.encode()).decode()


def decrypt(token: str) -> str:
    """Decrypt a token from encrypt(). Raises DecryptionError if it is invalid or altered."""
    try:
        return _fernet(settings.OTP_ENCRYPTION_KEY).decrypt(token.encode()).decode()
    except InvalidToken:
        raise DecryptionError from None


@cache
def _fernet(key: str) -> Fernet:
    return Fernet(key)
