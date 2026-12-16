"""OTP state in Redis db 2: the only module that knows the keys (architecture.md §8).

    otp:ch:{challenge_id}                  hash     code_hash, client_id, purpose, rh, attempts,
                                                    notification_id, expires_at    TTL: the OTP's
    otp:dl:{challenge_id}                  string   Fernet token of the code (worker) TTL: the OTP's
    otp:active:{client_id}:{purpose}:{rh}  string   current challenge_id             TTL: the OTP's
    otp:cd:{client_id}:{rh}                string   resend cooldown                  TTL: cooldown
    otp:hr:{client_id}:{rh}:{yyyymmddhh}   counter  sends in this UTC hour           TTL: 1 hour

`rh` is a keyed hash of the recipient (apps.core.crypto.recipient_hash), so no key contains an
email address. Redis holds no plaintext code: only its HMAC and the encrypted delivery copy.
Every multi-key change is one Lua script, so it is atomic and takes one round trip. Redis
errors become ServiceUnavailable (503 in the API).

The issue script reads the previous challenge's ID from the active pointer and builds its keys
inside Lua. That suits this standalone Redis with logical databases (which Redis Cluster
doesn't support anyway); a cluster would need hash tags and declared keys.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from uuid import UUID

import redis
from django.conf import settings
from redis.commands.core import Script

from apps.core.exceptions import RateLimited, ServiceUnavailable
from apps.core.redis import guard, otp_redis

CHALLENGE_PREFIX = "otp:ch:"
DELIVERY_PREFIX = "otp:dl:"
HOUR_SECONDS = 3600

# Rate limit first, so a refused request changes nothing. Then invalidate the previous
# challenge for this client, purpose and recipient, and write the new one with its TTL.
# Returns {0, previous notification id or false}, {1, cooldown ms left} or {2, 0} (hourly cap).
_ISSUE = """
if redis.call('EXISTS', KEYS[1]) == 1 then
  return {1, redis.call('PTTL', KEYS[1])}
end
if tonumber(redis.call('GET', KEYS[2]) or '0') >= tonumber(ARGV[2]) then
  return {2, 0}
end
local previous_notification = false
local previous = redis.call('GET', KEYS[3])
if previous then
  previous_notification = redis.call('HGET', ARGV[13] .. previous, 'notification_id')
  redis.call('DEL', ARGV[13] .. previous, ARGV[14] .. previous)
end
redis.call('HSET', KEYS[4], 'code_hash', ARGV[6], 'client_id', ARGV[8], 'purpose', ARGV[9],
  'rh', ARGV[10], 'attempts', 0, 'notification_id', ARGV[11], 'expires_at', ARGV[12])
redis.call('PEXPIRE', KEYS[4], ARGV[4])
redis.call('SET', KEYS[5], ARGV[7], 'PX', ARGV[4])
redis.call('SET', KEYS[3], ARGV[5], 'PX', ARGV[4])
if tonumber(ARGV[1]) > 0 then
  redis.call('SET', KEYS[1], '1', 'PX', ARGV[1])
end
if redis.call('INCR', KEYS[2]) == 1 then
  redis.call('PEXPIRE', KEYS[2], ARGV[3])
end
return {0, previous_notification}
"""

# Count one attempt, atomically, but only on the calling client's live challenge: anything
# else returns nil and costs nothing. Returns {attempt number, code_hash}.
_RECORD_ATTEMPT = """
if redis.call('HGET', KEYS[1], 'client_id') ~= ARGV[1] then
  return false
end
local attempts = redis.call('HINCRBY', KEYS[1], 'attempts', 1)
return {attempts, redis.call('HGET', KEYS[1], 'code_hash')}
"""


@dataclass(frozen=True)
class NewChallenge:
    """Everything issue() stores. Holds the code only as its hash and its encrypted copy."""

    challenge_id: UUID
    notification_id: UUID
    client_id: str
    purpose: str
    recipient_hash: str
    code_hash: str
    delivery_token: str
    ttl_seconds: int
    expires_at: datetime


@dataclass(frozen=True)
class Attempt:
    number: int  # 1 for the first attempt on this challenge
    code_hash: str


def issue(
    challenge: NewChallenge, *, cooldown_seconds: int, max_sends_per_hour: int, now: datetime
) -> str | None:
    """Check the send limits, replace the previous challenge and store the new one.

    One atomic script. Returns the previous challenge's notification ID (to cancel its email),
    or None. Raises RateLimited (resend cooldown, or the hourly cap: Retry-After is the end of
    the UTC hour) or ServiceUnavailable.
    """
    rh, client_id, cid = challenge.recipient_hash, challenge.client_id, challenge.challenge_id
    keys = [
        f"otp:cd:{client_id}:{rh}",
        f"otp:hr:{client_id}:{rh}:{now.astimezone(UTC):%Y%m%d%H}",
        f"otp:active:{client_id}:{challenge.purpose}:{rh}",
        _challenge_key(cid),
        _delivery_key(cid),
    ]
    args = [
        cooldown_seconds * 1000,
        max_sends_per_hour,
        HOUR_SECONDS * 1000,
        challenge.ttl_seconds * 1000,
        str(cid),
        challenge.code_hash,
        challenge.delivery_token,
        client_id,
        challenge.purpose,
        rh,
        str(challenge.notification_id),
        int(challenge.expires_at.timestamp()),
        CHALLENGE_PREFIX,
        DELIVERY_PREFIX,
    ]
    with _errors_as_unavailable():
        outcome, value = _script(_ISSUE)(keys=keys, args=args)
    if outcome == 1:
        raise RateLimited("Wait before requesting another code.", retry_after=value / 1000)
    if outcome == 2:
        seconds_left = HOUR_SECONDS - int(now.timestamp()) % HOUR_SECONDS
        raise RateLimited("Too many codes this hour for this recipient.", retry_after=seconds_left)
    return value or None


def record_attempt(challenge_id: UUID, *, client_id: str) -> Attempt | None:
    """Count one verification attempt. None if the challenge is gone or another client's."""
    with _errors_as_unavailable():
        reply = _script(_RECORD_ATTEMPT)(keys=[_challenge_key(challenge_id)], args=[client_id])
    if reply is None:
        return None
    number, code_hash = reply
    return Attempt(number=int(number), code_hash=code_hash)


def consume(challenge_id: UUID) -> bool:
    """Delete the challenge and its delivery copy. True only for the caller whose DEL removed
    the challenge, so two parallel correct codes succeed once (single use, FR-4.5)."""
    with _errors_as_unavailable(), otp_redis().pipeline(transaction=True) as pipe:
        removed, _ = (
            pipe.delete(_challenge_key(challenge_id)).delete(_delivery_key(challenge_id)).execute()
        )
    return removed == 1


def discard(challenge_id: UUID) -> None:
    """Delete the challenge and its delivery copy (too many wrong codes)."""
    with _errors_as_unavailable():
        otp_redis().delete(_challenge_key(challenge_id), _delivery_key(challenge_id))


def delivery_token(challenge_id: UUID) -> str | None:
    """The encrypted delivery copy; None once expired, superseded or used."""
    with _errors_as_unavailable():
        return otp_redis().get(_delivery_key(challenge_id))


def discard_delivery_copy(challenge_id: UUID) -> None:
    """Delete the delivery copy once the email is out, so the code is sent at most once."""
    with _errors_as_unavailable():
        otp_redis().delete(_delivery_key(challenge_id))


def _challenge_key(challenge_id: UUID) -> str:
    return f"{CHALLENGE_PREFIX}{challenge_id}"


def _delivery_key(challenge_id: UUID) -> str:
    return f"{DELIVERY_PREFIX}{challenge_id}"


def _script(source: str) -> Script:
    return _registered(otp_redis(), source)


@cache
def _registered(client: redis.Redis, source: str) -> Script:
    """One Script per client: runs by SHA (EVALSHA) and loads itself if Redis lost it."""
    return client.register_script(source)


@contextmanager
def _errors_as_unavailable() -> Iterator[None]:
    """Every Redis call of this module runs in here. While Redis is known to be down
    (apps/core/redis.py guard) the answer is ServiceUnavailable at once, without a call."""
    try:
        with guard(settings.REDIS_OTP_URL):
            yield
    except redis.RedisError as exc:
        raise ServiceUnavailable("The OTP service is temporarily unavailable.") from exc
