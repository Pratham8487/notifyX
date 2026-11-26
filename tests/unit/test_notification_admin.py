"""Notification admin is read-only: notifications are created through the API and change
status only through services.transition()."""

import pytest
from django.contrib import admin

from apps.notifications.admin import NotificationAdmin
from apps.notifications.models import Notification
from tests.factories import NotificationFactory


@pytest.fixture
def model_admin():
    return NotificationAdmin(Notification, admin.site)


def test_is_registered():
    assert isinstance(admin.site._registry[Notification], NotificationAdmin)


@pytest.mark.django_db
def test_is_view_only(model_admin, rf, admin_user):
    request = rf.get("/admin/notifications/notification/")
    request.user = admin_user
    assert model_admin.has_add_permission(request) is False
    assert model_admin.has_change_permission(request) is False
    assert model_admin.has_delete_permission(request) is False
    assert model_admin.has_view_permission(request) is True


@pytest.mark.django_db
def test_changelist_renders(admin_client):
    NotificationFactory()
    response = admin_client.get("/admin/notifications/notification/")
    assert response.status_code == 200
