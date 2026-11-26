"""APIClient admin: no add/delete, deactivate and rotate actions, keys never stored."""

import re

import pytest
from django.contrib import admin
from django.contrib.messages.storage.fallback import FallbackStorage

from apps.clients.admin import APIClientAdmin
from apps.clients.models import APIClient as ClientApp
from apps.clients.services import create_client, get_client_for_key

KEY_FORMAT = re.compile(r"nx_[0-9a-f]{8}_[A-Za-z0-9_-]{43}")

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_request(rf, admin_user):
    request = rf.post("/admin/clients/apiclient/")
    request.user = admin_user
    request.session = {}
    request._messages = FallbackStorage(request)
    return request


@pytest.fixture
def model_admin():
    return APIClientAdmin(ClientApp, admin.site)


def test_is_registered():
    assert isinstance(admin.site._registry[ClientApp], APIClientAdmin)


def test_clients_are_created_by_command_and_never_deleted(model_admin, admin_request):
    assert model_admin.has_add_permission(admin_request) is False
    assert model_admin.has_delete_permission(admin_request) is False


def test_key_hash_is_never_shown(model_admin, admin_request):
    fields = model_admin.get_fields(admin_request)
    assert "key_hash" not in fields
    assert "key_prefix" in model_admin.get_readonly_fields(admin_request)


def test_deactivate_action(model_admin, admin_request):
    client, _ = create_client("demo-shop")

    model_admin.deactivate_clients(admin_request, ClientApp.objects.filter(pk=client.pk))

    assert ClientApp.objects.get(pk=client.pk).is_active is False


def test_rotate_action_shows_each_new_key_once_without_storing_it(model_admin, admin_request):
    client, old_key = create_client("demo-shop")

    response = model_admin.rotate_keys(admin_request, ClientApp.objects.filter(pk=client.pk))
    response.render()
    content = response.content.decode()

    new_keys = KEY_FORMAT.findall(content)
    assert len(new_keys) == 1
    assert get_client_for_key(new_keys[0]) == client
    assert get_client_for_key(old_key) is None
    assert "no-store" in response["Cache-Control"]
    assert not list(admin_request._messages)  # the key is not put in the messages storage
