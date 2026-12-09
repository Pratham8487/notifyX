"""apps.email_templates services and model: versions, immutability, resolution, constraints."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.core.exceptions import NotFound, TemplateError
from apps.email_templates.models import EmailTemplate
from apps.email_templates.services import create_template, create_version, resolve
from tests.factories import EmailTemplateFactory

pytestmark = pytest.mark.django_db

BODY = {"subject": "Hi {{ name }}", "html_body": "<p>Hi {{ name }}</p>", "text_body": ""}


def test_create_template_makes_version_1(client_app):
    template = create_template(client_app, name="welcome", **BODY)
    assert (template.api_client, template.name, template.version) == (client_app, "welcome", 1)
    assert template.is_active is True


def test_create_template_rejects_a_duplicate_name(client_app):
    create_template(client_app, name="welcome", **BODY)
    with pytest.raises(ValidationError, match="already exists"):
        create_template(client_app, name="welcome", **BODY)


def test_a_concurrent_duplicate_create_is_still_a_validation_error(client_app, mocker):
    """If another request inserts the same name between the check and the INSERT, the
    unique constraint fires; the client still gets "already exists", not a 500."""
    create_template(client_app, name="welcome", **BODY)
    not_found_yet = mocker.MagicMock()
    not_found_yet.exists.return_value = False
    mocker.patch.object(EmailTemplate.objects, "filter", return_value=not_found_yet)

    with pytest.raises(ValidationError, match="already exists"):
        create_template(client_app, name="welcome", **BODY)


def test_two_clients_may_use_the_same_name(client_app, other_client_app):
    create_template(client_app, name="welcome", **BODY)
    create_template(other_client_app, name="welcome", **BODY)
    assert EmailTemplate.objects.filter(name="welcome").count() == 2


def test_create_template_requires_a_body(client_app):
    with pytest.raises(ValidationError, match="body"):
        create_template(client_app, name="welcome", subject="Hi", html_body="", text_body="")


def test_create_template_checks_syntax_and_saves_nothing(client_app):
    with pytest.raises(TemplateError):
        create_template(client_app, name="welcome", subject="Hi", html_body="{% if %}")
    # Only the client's: the system otp_default template is seeded by migration (Phase 3).
    assert not EmailTemplate.objects.filter(api_client=client_app).exists()


def test_create_version_adds_n_plus_1_and_leaves_old_rows_untouched(client_app):
    first = create_template(client_app, name="welcome", **BODY)

    second = create_version(client_app, name="welcome", subject="New", html_body="<p>v2</p>")

    assert second.version == 2
    first.refresh_from_db()
    assert (first.version, first.subject) == (1, "Hi {{ name }}")


def test_create_version_checks_syntax(client_app):
    create_template(client_app, name="welcome", **BODY)
    with pytest.raises(TemplateError):
        create_version(client_app, name="welcome", subject="Hi", html_body="{{ x")


def test_create_version_of_an_unknown_template_is_not_found(client_app):
    with pytest.raises(NotFound):
        create_version(client_app, name="nope", **BODY)


def test_create_version_of_another_clients_template_is_not_found(client_app, other_client_app):
    create_template(other_client_app, name="welcome", **BODY)
    with pytest.raises(NotFound):
        create_version(client_app, name="welcome", **BODY)


def test_resolve_returns_the_latest_active_version(client_app):
    create_template(client_app, name="welcome", **BODY)
    create_version(client_app, name="welcome", subject="v2", text_body="v2")
    third = create_version(client_app, name="welcome", subject="v3", text_body="v3")
    EmailTemplate.objects.filter(pk=third.pk).update(is_active=False)

    assert resolve(client_app, "welcome").version == 2


def test_resolve_unknown_or_foreign_name_is_not_found(client_app, other_client_app):
    create_template(other_client_app, name="welcome", **BODY)
    with pytest.raises(NotFound):
        resolve(client_app, "welcome")


def test_latest_active_gives_one_row_per_name(client_app):
    EmailTemplateFactory(api_client=client_app, name="a", version=1)
    EmailTemplateFactory(api_client=client_app, name="a", version=2)
    EmailTemplateFactory(api_client=client_app, name="b", version=1)

    rows = EmailTemplate.objects.filter(api_client=client_app).latest_active()

    assert sorted((row.name, row.version) for row in rows) == [("a", 2), ("b", 1)]


def test_versions_are_unique_even_for_system_templates():
    """api_client NULL = system template (Phase 3); NULLs must not escape the constraint."""
    EmailTemplate.objects.create(api_client=None, name="otp", version=1, subject="x", text_body="x")
    with pytest.raises(IntegrityError), transaction.atomic():
        EmailTemplate.objects.create(
            api_client=None, name="otp", version=1, subject="x", text_body="x"
        )


def test_the_database_requires_at_least_one_body(client_app):
    with pytest.raises(IntegrityError), transaction.atomic():
        EmailTemplate.objects.create(api_client=client_app, name="x", subject="x")


def test_str_shows_name_and_version(client_app):
    assert str(EmailTemplateFactory(api_client=client_app, name="welcome", version=3)) == (
        "welcome v3"
    )
