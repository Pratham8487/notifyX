"""Notifications: create one, and change its status (architecture.md §5.1, §6; PRD FR-2).

Every status change goes through transition() (rules.md golden rule 5). Sending arrives in
task 1.7 (deliver()).
"""

import logging
from collections.abc import Iterable
from typing import Any
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db.models.functions import Now

from apps.clients.models import APIClient
from apps.core.exceptions import InvalidTransition, NotFound, TemplateError
from apps.core.validators import validate_recipient
from apps.email_templates import services as template_services
from apps.email_templates.rendering import render_email
from apps.notifications.enums import TRANSITIONS, Kind, Priority, Status
from apps.notifications.models import Notification

logger = logging.getLogger(__name__)

# The lifecycle timestamp each status writes (delivered_at arrives in Phase 5).
TIMESTAMP_FIELDS: dict[Status, str] = {
    Status.QUEUED: "queued_at",
    Status.PROCESSING: "processing_started_at",
    Status.SENT: "sent_at",
    Status.FAILED: "failed_at",
}


def create_notification(
    api_client: APIClient,
    *,
    recipient: str,
    template_name: str,
    context: dict[str, Any] | None = None,
    priority: str = Priority.NORMAL,
) -> Notification:
    """Validate, test-render and store a new PENDING notification for `api_client`.

    The client's latest active version of `template_name` is pinned on the row. The render
    only proves that the context is complete and safe; the email is rendered again from the
    pinned version when it is sent.

    Side effect: one INSERT. Raises ValidationError (on "recipient") or TemplateError
    (unknown template, undefined variable, sandbox violation); nothing is stored then.
    Never logs the recipient or the context.
    """
    context = {} if context is None else context
    try:
        recipient = validate_recipient(recipient)
    except ValidationError as exc:
        raise ValidationError({"recipient": exc.messages}) from exc
    try:
        template = template_services.resolve(api_client, template_name)
    except NotFound as exc:
        raise TemplateError(
            f"Template '{template_name}' was not found.",
            details={"template": [f"Unknown template: {template_name}"]},
        ) from exc
    render_email(template, context)

    notification = Notification.objects.create(
        api_client=api_client,
        template=template,
        kind=Kind.STANDARD,
        priority=Priority(priority),
        recipient=recipient,
        context=context,
    )
    logger.info(
        "notification_created",
        extra={
            "notification_id": str(notification.id),
            "client_id": str(api_client.id),
            "template_name": template.name,
            "template_version": template.version,
        },
    )
    return notification


def transition(
    notification_id: UUID | str,
    to: Status | str,
    *,
    allowed_from: Iterable[Status | str],
    **fields: Any,
) -> bool:
    """Move a notification to `to`, but only if its status is still one of `allowed_from`.

    One conditional `UPDATE ... WHERE id = %s AND status IN (allowed_from)`. PostgreSQL
    re-checks the status itself, so when callers race, exactly one wins. The UPDATE writes
    the status, the lifecycle timestamp for `to` and `updated_at` (both from the database
    clock), plus `fields`, e.g. `provider_message_id=...` or `attempt_count=F(...) + 1`.

    Returns True if the row changed. False means it was already handled, is out of order or
    doesn't exist; callers treat that as a no-op.

    Raises, before touching the database: InvalidTransition if the state machine forbids
    any `allowed_from` -> `to` (a bug in the caller); ValueError for an unknown status;
    TypeError if `fields` tries to set the status or the timestamp this call writes.
    """
    target = Status(to)
    sources = {Status(source) for source in allowed_from}
    forbidden = sorted(source for source in sources if target not in TRANSITIONS[source])
    if not sources or forbidden:
        raise InvalidTransition(
            f"{target} cannot be reached from {', '.join(forbidden) or 'no status'}."
        )

    stamp = TIMESTAMP_FIELDS.get(target)
    reserved = {"status", stamp} & fields.keys()
    if reserved:
        raise TypeError(f"transition() sets {', '.join(sorted(reserved))} itself.")

    updates: dict[str, Any] = {**fields, "status": target, "updated_at": Now()}
    if stamp:
        updates[stamp] = Now()
    changed = Notification.objects.filter(pk=notification_id, status__in=sources).update(**updates)
    return changed == 1
