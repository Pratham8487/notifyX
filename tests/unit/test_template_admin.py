"""EmailTemplate admin is read-only: template rows are immutable and created via the API."""

import pytest
from django.contrib import admin

from apps.email_templates.admin import EmailTemplateAdmin
from apps.email_templates.models import EmailTemplate


@pytest.fixture
def model_admin():
    return EmailTemplateAdmin(EmailTemplate, admin.site)


def test_is_registered():
    assert isinstance(admin.site._registry[EmailTemplate], EmailTemplateAdmin)


@pytest.mark.django_db
def test_is_view_only(model_admin, rf, admin_user):
    request = rf.get("/admin/email_templates/emailtemplate/")
    request.user = admin_user
    assert model_admin.has_add_permission(request) is False
    assert model_admin.has_change_permission(request) is False
    assert model_admin.has_delete_permission(request) is False
    assert model_admin.has_view_permission(request) is True
