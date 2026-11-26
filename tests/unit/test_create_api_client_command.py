"""The create_api_client management command prints the new key exactly once."""

import re
from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.clients.models import APIClient as ClientApp
from apps.clients.services import get_client_for_key

KEY_FORMAT = re.compile(r"nx_[0-9a-f]{8}_[A-Za-z0-9_-]{43}")

pytestmark = pytest.mark.django_db


def run(*args) -> str:
    out = StringIO()
    call_command("create_api_client", *args, stdout=out)
    return out.getvalue()


def test_creates_a_client_and_prints_a_working_key_once():
    output = run("demo-shop")

    keys = KEY_FORMAT.findall(output)
    assert len(keys) == 1
    client = ClientApp.objects.get(name="demo-shop")
    assert get_client_for_key(keys[0]) == client
    assert "shown once" in output


def test_accepts_a_from_email():
    run("demo-shop", "--from-email", "orders@shop.example")
    assert ClientApp.objects.get(name="demo-shop").from_email == "orders@shop.example"


def test_duplicate_name_is_a_command_error():
    run("demo-shop")
    with pytest.raises(CommandError, match="already exists"):
        run("demo-shop")


def test_invalid_from_email_is_a_command_error():
    with pytest.raises(CommandError):
        run("demo-shop", "--from-email", "not-an-email")
