"""apps.clients.services: key generation, hashing, lookup, rotation and deactivation."""

import hashlib
import hmac
import re
from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.clients import services
from apps.clients.models import APIClient as ClientApp
from apps.clients.services import (
    create_client,
    deactivate,
    generate_api_key,
    get_client_for_key,
    hash_api_key,
    rotate_key,
    touch_last_used,
)
from tests.factories import ClientAppFactory

KEY_FORMAT = re.compile(r"nx_[0-9a-f]{8}_[A-Za-z0-9_-]{43}")


# --- key generation ------------------------------------------------------------------------


def test_generated_key_has_the_documented_format():
    raw_key, prefix, key_hash = generate_api_key()
    assert KEY_FORMAT.fullmatch(raw_key)
    assert raw_key.startswith(f"nx_{prefix}_")
    assert key_hash == hashlib.sha256(raw_key.encode()).hexdigest()


def test_generated_keys_are_unique():
    keys = {generate_api_key()[0] for _ in range(50)}
    assert len(keys) == 50


def test_hash_api_key_is_sha256_hex():
    assert hash_api_key("nx_abc") == hashlib.sha256(b"nx_abc").hexdigest()


# --- create_client ---------------------------------------------------------------------------


@pytest.mark.django_db
def test_create_client_stores_only_the_hash():
    client, raw_key = create_client("demo-shop")

    stored = ClientApp.objects.get(pk=client.pk)
    assert stored.key_hash == hash_api_key(raw_key)
    assert len(stored.key_hash) == 64
    # The whole secret (it may itself contain "_", hence maxsplit) is never stored.
    assert raw_key.split("_", 2)[2] not in stored.key_hash
    assert stored.key_prefix == raw_key.split("_")[1]
    assert stored.is_active is True
    assert stored.from_email == ""


@pytest.mark.django_db
def test_create_client_normalizes_from_email():
    client, _ = create_client("demo-shop", from_email="  Orders@Shop.EXAMPLE ")
    assert client.from_email == "Orders@shop.example"


@pytest.mark.django_db
def test_create_client_rejects_an_invalid_from_email():
    with pytest.raises(ValidationError):
        create_client("demo-shop", from_email="orders@shop.example\r\nBcc: x@y.example")
    assert not ClientApp.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("name", ["", "   ", "x" * 101])
def test_create_client_rejects_a_blank_or_long_name(name):
    with pytest.raises(ValidationError):
        create_client(name)


@pytest.mark.django_db
def test_create_client_rejects_a_duplicate_name():
    create_client("demo-shop")
    with pytest.raises(ValidationError, match="already exists"):
        create_client("demo-shop")


# --- lookup --------------------------------------------------------------------------------


@pytest.mark.django_db
def test_get_client_for_key_finds_the_active_client():
    client, raw_key = create_client("demo-shop")
    assert get_client_for_key(raw_key) == client


@pytest.mark.django_db
def test_get_client_for_key_uses_a_constant_time_comparison(mocker):
    _, raw_key = create_client("demo-shop")
    spy = mocker.spy(hmac, "compare_digest")

    get_client_for_key(raw_key)

    assert spy.call_count >= 1


@pytest.mark.django_db
@pytest.mark.parametrize(
    "transform",
    [
        lambda key: key[:-1] + ("A" if key[-1] != "A" else "B"),  # right prefix, wrong secret
        lambda key: "nx_00000000_" + key.split("_", 2)[2],  # unknown prefix
        lambda key: key.upper(),  # malformed
        lambda key: "",
        lambda key: key + "x",
    ],
)
def test_get_client_for_key_rejects_wrong_keys(transform):
    _, raw_key = create_client("demo-shop")
    assert get_client_for_key(transform(raw_key)) is None


@pytest.mark.django_db
def test_get_client_for_key_ignores_inactive_clients():
    client, raw_key = create_client("demo-shop")
    deactivate(client)
    assert get_client_for_key(raw_key) is None


# --- rotate / deactivate -------------------------------------------------------------------


@pytest.mark.django_db
def test_rotate_key_replaces_the_key():
    client, old_key = create_client("demo-shop")

    new_key = rotate_key(client)

    assert new_key != old_key
    assert KEY_FORMAT.fullmatch(new_key)
    assert get_client_for_key(old_key) is None
    assert get_client_for_key(new_key) == client


@pytest.mark.django_db
def test_deactivate_sets_is_active_false():
    client, _ = create_client("demo-shop")
    deactivate(client)
    assert ClientApp.objects.get(pk=client.pk).is_active is False


# --- last_used_at --------------------------------------------------------------------------


@pytest.mark.django_db
def test_touch_last_used_sets_the_timestamp():
    client, _ = create_client("demo-shop")
    touch_last_used(client)
    assert ClientApp.objects.get(pk=client.pk).last_used_at is not None


@pytest.mark.django_db
def test_touch_last_used_writes_at_most_once_per_minute():
    client, _ = create_client("demo-shop")
    recent = timezone.now() - timedelta(seconds=30)
    ClientApp.objects.filter(pk=client.pk).update(last_used_at=recent)

    touch_last_used(client)

    assert ClientApp.objects.get(pk=client.pk).last_used_at == recent


@pytest.mark.django_db
def test_touch_last_used_refreshes_an_old_timestamp():
    client, _ = create_client("demo-shop")
    old = timezone.now() - timedelta(minutes=2)
    ClientApp.objects.filter(pk=client.pk).update(last_used_at=old)

    touch_last_used(client)

    assert ClientApp.objects.get(pk=client.pk).last_used_at > old


# --- model and factory ----------------------------------------------------------------------


@pytest.mark.django_db
def test_factory_builds_a_client_with_a_working_raw_key():
    client = ClientAppFactory()
    assert get_client_for_key(client.raw_key) == client
    assert str(client) == client.name


def test_a_client_counts_as_authenticated_for_drf():
    assert ClientApp.is_authenticated is True
    assert ClientApp.is_anonymous is False


def test_services_module_exposes_no_plaintext_key_storage():
    field_names = {field.name for field in ClientApp._meta.get_fields()}
    assert "key" not in field_names
    assert "raw_key" not in field_names
    assert services.KEY_PREFIX_LENGTH == 8
