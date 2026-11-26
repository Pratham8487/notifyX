"""API-key authentication through the full stack (middleware, DRF, error envelope).

Uses the test-only /whoami/ endpoint, which relies on the project's default authentication
and permission classes, because the real endpoints arrive in tasks 1.5 and 1.6.
"""

import pytest

from apps.clients.services import deactivate, rotate_key

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.testapp.urls")]

URL = "/whoami/"


def assert_401(response, raw_key: str | None = None):
    assert response.status_code == 401
    body = response.json()
    assert body["error"]["code"] == "authentication_failed"
    assert body["error"]["request_id"] == response["X-Request-ID"]
    assert response["WWW-Authenticate"] == "Api-Key"
    if raw_key:
        assert raw_key not in response.content.decode()


def test_a_valid_key_authenticates_as_its_client(auth_client):
    response = auth_client.get(URL)
    assert response.status_code == 200
    assert response.json() == {"client": "test-shop"}


def test_a_missing_key_is_401(api_client):
    assert_401(api_client.get(URL))


@pytest.mark.parametrize(
    "header",
    [
        "Api-Key",  # no key
        "Api-Key one two",  # too many parts
        "Api-Key not-a-key",  # wrong format
        "Api-Key nx_00000000_" + "a" * 43,  # well-formed but unknown
        "Api-Key nx_été",  # non-ASCII bytes
        "Bearer something",  # another scheme
    ],
)
def test_a_malformed_or_unknown_key_is_401(api_client, header):
    api_client.credentials(HTTP_AUTHORIZATION=header)
    assert_401(api_client.get(URL))


def test_a_wrong_secret_with_a_real_prefix_is_401(api_client, client_app):
    tampered = client_app.raw_key[:-1] + ("A" if client_app.raw_key[-1] != "A" else "B")
    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {tampered}")
    assert_401(api_client.get(URL), raw_key=tampered)


def test_an_inactive_client_is_401(api_client, client_app):
    deactivate(client_app)
    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {client_app.raw_key}")
    assert_401(api_client.get(URL), raw_key=client_app.raw_key)


def test_after_rotation_the_old_key_is_401_and_the_new_key_works(api_client, client_app):
    new_key = rotate_key(client_app)

    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {client_app.raw_key}")
    assert_401(api_client.get(URL))

    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {new_key}")
    assert api_client.get(URL).status_code == 200


def test_clients_are_told_apart(auth_client, other_client_app, api_client):
    assert auth_client.get(URL).json() == {"client": "test-shop"}

    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {other_client_app.raw_key}")
    assert api_client.get(URL).json() == {"client": "other-shop"}
