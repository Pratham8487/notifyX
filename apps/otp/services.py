"""OTP send, verify and delivery (PRD FR-4; architecture.md §5.2, §11; rules.md §9).

The plaintext code exists only in memory: in the API while the challenge is created, and in
the otp worker while the email is rendered. Redis keeps an HMAC of it for verification and a
Fernet-encrypted copy for the worker, both expiring with the code. PostgreSQL, broker
messages, logs and API responses never contain it (FR-4.2, FR-4.3).

    send_otp()     API: limits, new challenge (old one invalidated), OTP notification
    deliver_otp()  worker: decrypt the delivery copy, render, send, delete the copy
    verify_otp()   API: count the attempt, constant-time compare, single use
"""

import logging
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.utils import timezone

from apps.clients.models import APIClient
from apps.core import crypto, metrics
from apps.core.exceptions import (
    NotFound,
    OTPAttemptsExceeded,
    OTPError,
    OTPExpired,
    OTPInvalid,
)
from apps.core.validators import validate_recipient
from apps.email_templates import services as template_services
from apps.email_templates.models import EmailTemplate
from apps.email_templates.rendering import render_email
from apps.notifications import services as notification_services
from apps.notifications.models import Notification
from apps.notifications.services import Delivery, DeliveryCancelled
from apps.otp import store

logger = logging.getLogger(__name__)

OTP_LENGTH = 6
# last_error_code of an OTP email that was never sent.
SUPERSEDED = "otp_superseded"  # a newer code was requested before a worker took this one
EXPIRED = "otp_expired"  # the code expired before a worker could send it
UNAVAILABLE = "otp_unavailable"  # the delivery copy is gone: superseded or already used


@dataclass(frozen=True)
class SentOtp:
    """What POST /api/v1/otp/send/ returns. Never the code (FR-4.1)."""

    challenge_id: UUID
    notification_id: UUID
    expires_at: datetime


# Pure helpers (phases.md task 3.1): no I/O.


def generate_otp() -> str:
    """Six random digits from the OS CSPRNG, zero-padded (rules.md §9)."""
    return f"{secrets.randbelow(10**OTP_LENGTH):0{OTP_LENGTH}d}"


def hash_otp(challenge_id: UUID | str, code: str) -> str:
    """HMAC-SHA256(OTP_HASH_SECRET, "challenge_id:code"): useless without the server secret,
    and different per challenge, so equal codes never share a hash."""
    return crypto.hmac_sha256_hex(settings.OTP_HASH_SECRET, f"{challenge_id}:{code}")


def verify_otp_hash(challenge_id: UUID | str, code: str, expected_hash: str) -> bool:
    """Compare in constant time (FR-4.5)."""
    return crypto.constant_time_equals(hash_otp(challenge_id, code), expected_hash)


def is_expired(expires_at: datetime, now: datetime) -> bool:
    return now >= expires_at


# Send (API)


def send_otp(api_client: APIClient, *, recipient: str, purpose: str) -> SentOtp:
    """Create a challenge and queue its email on the `otp` worker pool (FR-4.1, 4.7, 4.8).

    Order: validate and test-render first, so a bad request changes nothing; then one atomic
    Redis script checks the resend cooldown and hourly cap, invalidates the previous challenge
    for this client, purpose and recipient, and stores the new one; then the notification row
    is stored and published; last, the superseded email is cancelled if no worker took it.

    Raises ValidationError (recipient, purpose), TemplateError (a client's own otp_default
    template that doesn't render), RateLimited, ServiceUnavailable (Redis down). Side effects:
    Redis db 2 writes, the notification and its outbox event INSERTed together, one broker
    publish, an UPDATE when a code is superseded, logs with IDs only.
    """
    try:
        recipient = validate_recipient(recipient)
    except ValidationError as exc:
        raise ValidationError({"recipient": exc.messages}) from exc
    if purpose not in settings.OTP_PURPOSES:
        raise ValidationError({"purpose": [f"Must be one of: {', '.join(settings.OTP_PURPOSES)}."]})

    template = _otp_template(api_client)
    ttl = settings.OTP_TTL_SECONDS
    context = {"purpose": purpose, "expires_in_minutes": max(1, ttl // 60)}
    render_email(template, {**context, "code": "0" * OTP_LENGTH})  # nothing stored yet

    now = timezone.now()
    challenge_id, notification_id = uuid.uuid4(), uuid.uuid4()
    expires_at = now + timedelta(seconds=ttl)
    previous_notification_id = store.issue(
        _new_challenge(
            api_client, challenge_id, notification_id, recipient, purpose, ttl, expires_at
        ),
        cooldown_seconds=settings.OTP_RESEND_COOLDOWN_SECONDS,
        max_sends_per_hour=settings.OTP_MAX_SENDS_PER_HOUR,
        now=now,
    )
    notification_services.create_otp_notification(
        api_client,
        notification_id=notification_id,
        recipient=recipient,
        template=template,
        context=context,
        challenge_id=challenge_id,
        expires_at=expires_at,
    )
    if previous_notification_id:
        notification_services.cancel(previous_notification_id, reason=SUPERSEDED)
    logger.info(
        "otp_sent",
        extra={
            "otp_challenge_id": str(challenge_id),
            "notification_id": str(notification_id),
            "client_id": str(api_client.id),
            "purpose": purpose,
        },
    )
    return SentOtp(
        challenge_id=challenge_id, notification_id=notification_id, expires_at=expires_at
    )


def _new_challenge(
    api_client: APIClient,
    challenge_id: UUID,
    notification_id: UUID,
    recipient: str,
    purpose: str,
    ttl: int,
    expires_at: datetime,
) -> store.NewChallenge:
    """Generate the code and keep only its hash and encrypted copy; the code itself goes out
    of scope when this returns."""
    code = generate_otp()
    return store.NewChallenge(
        challenge_id=challenge_id,
        notification_id=notification_id,
        client_id=str(api_client.id),
        purpose=purpose,
        recipient_hash=crypto.recipient_hash(recipient),
        code_hash=hash_otp(challenge_id, code),
        delivery_token=crypto.encrypt(code),
        ttl_seconds=ttl,
        expires_at=expires_at,
    )


def _otp_template(api_client: APIClient) -> EmailTemplate:
    """The client's own otp_default template, else the system one (FR-3.6)."""
    try:
        return template_services.resolve(api_client, settings.OTP_TEMPLATE_NAME)
    except NotFound as exc:
        raise ImproperlyConfigured(
            f"The system template {settings.OTP_TEMPLATE_NAME!r} is missing; run migrate."
        ) from exc


# Delivery (otp worker)


def deliver_otp(notification_id: UUID | str) -> Delivery:
    """Send one OTP email: the body of the send_otp_email task (phases.md task 3.4).

    notifications.services.deliver() claims, sends and records the row; this adds the code
    from the encrypted delivery copy in memory only, and deletes the copy once the provider has
    accepted the email. A code that expired, was superseded or was already used is never sent:
    the row ends CANCELLED (FR-4.9). A transient failure is retried only while the wait ends
    before the code expires (FR-6.1); the delivery copy stays in Redis until the email is
    accepted, so the retry can still read it. Idempotent like deliver(), whose result this
    returns.
    """
    return notification_services.deliver(
        notification_id, extra_context=_code_context, after_send=_discard_delivery_copy
    )


def _code_context(notification: Notification) -> dict[str, Any]:
    """{"code": ...} from the delivery copy, or DeliveryCancelled. Raises ServiceUnavailable
    if Redis is down (a transient error: retried), and crypto.DecryptionError if this worker's
    OTP_ENCRYPTION_KEY isn't the API's (the row then fails as unhandled_error, logged with its
    traceback)."""
    challenge_id, expires_at = notification.otp_challenge_id, notification.expires_at
    if challenge_id is None or expires_at is None:
        raise DeliveryCancelled(UNAVAILABLE)
    if is_expired(expires_at, timezone.now()):
        raise DeliveryCancelled(EXPIRED)
    token = store.delivery_token(challenge_id)
    if token is None:
        raise DeliveryCancelled(UNAVAILABLE)
    return {"code": crypto.decrypt(token)}


def _discard_delivery_copy(notification: Notification) -> None:
    store.discard_delivery_copy(notification.otp_challenge_id)


# Verify (API)


def verify_otp(api_client: APIClient, *, challenge_id: UUID, code: str) -> None:
    """Check a code against the client's challenge; returns only when it is correct.

    Counts the result for the metrics (verified, invalid, expired, attempts_exceeded) and
    otherwise is _check_otp(), which documents the rules, errors and side effects.
    """
    try:
        _check_otp(api_client, challenge_id=challenge_id, code=code)
    except OTPError as exc:
        metrics.otp_verification(exc.code.removeprefix("otp_"))
        raise
    metrics.otp_verification("verified")


def _check_otp(api_client: APIClient, *, challenge_id: UUID, code: str) -> None:
    """Check a code against the client's challenge; returns only when it is correct.

    The attempt is counted atomically before the comparison, so parallel guesses can't pass
    OTP_MAX_ATTEMPTS: one numbered past the limit is refused without a comparison, and the
    last allowed wrong code deletes the challenge (FR-4.6). A correct code succeeds only for the
    caller whose DEL removed the challenge (single use, FR-4.5).

    Raises OTPExpired (expired, used, superseded, another client's or unknown: one answer,
    FR-4.10), OTPInvalid (with attempts_remaining), OTPAttemptsExceeded, ServiceUnavailable.
    Side effects: Redis db 2 writes, logs with IDs only.
    """
    log = {"otp_challenge_id": str(challenge_id), "client_id": str(api_client.id)}
    attempt = store.record_attempt(challenge_id, client_id=str(api_client.id))
    if attempt is None:
        logger.info("otp_verify_failed", extra={**log, "reason": OTPExpired.code})
        raise OTPExpired

    max_attempts = settings.OTP_MAX_ATTEMPTS
    log["attempt"] = attempt.number
    if attempt.number > max_attempts:
        store.discard(challenge_id)
        logger.warning("otp_verify_failed", extra={**log, "reason": OTPAttemptsExceeded.code})
        raise OTPAttemptsExceeded

    if verify_otp_hash(challenge_id, code, attempt.code_hash):
        if store.consume(challenge_id):
            logger.info("otp_verified", extra=log)
            return
        logger.info("otp_verify_failed", extra={**log, "reason": "otp_already_used"})
        raise OTPExpired

    remaining = max_attempts - attempt.number
    if remaining == 0:
        store.discard(challenge_id)
        logger.warning("otp_verify_failed", extra={**log, "reason": OTPAttemptsExceeded.code})
        raise OTPAttemptsExceeded
    logger.info("otp_verify_failed", extra={**log, "reason": OTPInvalid.code})
    raise OTPInvalid(attempts_remaining=remaining)
