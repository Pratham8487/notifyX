"""Email templates: create, version and resolve (architecture.md §7, PRD FR-3).

Rows are immutable: an update inserts version n+1. Syntax is validated before anything is
saved. Business errors are Django ValidationError (400) or NotFound (404).
"""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import F, Max, Q

from apps.clients.models import APIClient
from apps.core.exceptions import NotFound
from apps.email_templates.models import EmailTemplate
from apps.email_templates.rendering import validate_template

TEMPLATE_NOT_FOUND = "Template not found."


def create_template(
    api_client: APIClient, *, name: str, subject: str, html_body: str = "", text_body: str = ""
) -> EmailTemplate:
    """Create version 1 of a new template for `api_client`.

    Side effect: one INSERT. Raises ValidationError (no body, or the name already exists for
    this client) or TemplateError (syntax).
    """
    _check_content(subject, html_body, text_body)
    duplicate = ValidationError(
        {"name": [f"A template named '{name}' already exists. Use PUT to add a new version."]},
        code="unique",
    )
    if EmailTemplate.objects.filter(api_client=api_client, name=name).exists():
        raise duplicate
    try:
        with transaction.atomic():
            return EmailTemplate.objects.create(
                api_client=api_client,
                name=name,
                version=1,
                subject=subject,
                html_body=html_body,
                text_body=text_body,
            )
    except IntegrityError as exc:  # a concurrent create with the same name won the race
        raise duplicate from exc


def create_version(
    api_client: APIClient, *, name: str, subject: str, html_body: str = "", text_body: str = ""
) -> EmailTemplate:
    """Add version n+1 of the client's template `name`; earlier versions stay unchanged.

    Side effects, in one transaction: row locks on the existing versions, then one INSERT.
    Locking first and reading the highest version afterwards gives concurrent updates
    distinct numbers. Raises NotFound (unknown name, or another client's), ValidationError
    or TemplateError.
    """
    _check_content(subject, html_body, text_body)
    with transaction.atomic():
        versions = EmailTemplate.objects.filter(api_client=api_client, name=name)
        if not list(versions.select_for_update().values_list("pk", flat=True)):
            raise NotFound(TEMPLATE_NOT_FOUND)
        latest = versions.aggregate(latest=Max("version"))["latest"]
        return EmailTemplate.objects.create(
            api_client=api_client,
            name=name,
            version=latest + 1,
            subject=subject,
            html_body=html_body,
            text_body=text_body,
        )


def resolve(api_client: APIClient, name: str) -> EmailTemplate:
    """Return the latest active version of template `name` for this client. Read-only.

    The client's own template wins; otherwise the system template of that name, which every
    client can use (PRD FR-3.6, e.g. `otp_default`). One query. Raises NotFound.
    """
    template = (
        EmailTemplate.objects.filter(
            Q(api_client=api_client) | Q(api_client__isnull=True), name=name, is_active=True
        )
        .order_by(F("api_client").asc(nulls_last=True), "-version")
        .first()
    )
    if template is None:
        raise NotFound(TEMPLATE_NOT_FOUND)
    return template


def _check_content(subject: str, html_body: str, text_body: str) -> None:
    if not html_body and not text_body:
        raise ValidationError("A template needs an html_body or a text_body.", code="required")
    validate_template(subject=subject, html_body=html_body, text_body=text_body)
