"""Template API: create, list, retrieve, new versions, validation and syntax errors."""

import pytest

pytestmark = pytest.mark.django_db

URL = "/api/v1/templates/"
PAYLOAD = {
    "name": "order_receipt",
    "subject": "Your order {{ order_id }}",
    "html_body": "<p>Hi {{ customer_name }}, you paid {{ amount }}.</p>",
    "text_body": "Hi {{ customer_name }}, you paid {{ amount }}.",
}


def detail_url(name: str) -> str:
    return f"{URL}{name}/"


def create(client, **changes):
    return client.post(URL, {**PAYLOAD, **changes}, format="json")


def error(response) -> dict:
    return response.json()["error"]


# --- create ----------------------------------------------------------------------------------


def test_create_returns_201_with_version_1(auth_client):
    response = create(auth_client)

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "order_receipt"
    assert body["version"] == 1
    assert body["subject"] == PAYLOAD["subject"]
    assert body["is_active"] is True
    assert {"id", "created_at"} <= body.keys()
    assert "api_client" not in body


def test_timestamps_are_ist(auth_client):
    """Architecture §10: ISO-8601 in IST, always with the +05:30 offset."""
    created_at = create(auth_client).json()["created_at"]
    assert created_at.endswith("+05:30")
    assert auth_client.get(detail_url("order_receipt")).json()["created_at"] == created_at


def test_create_requires_an_api_key(api_client):
    response = create(api_client)
    assert response.status_code == 401
    assert error(response)["code"] == "authentication_failed"


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"name": "Bad Name!"}, "name"),
        ({"name": ""}, "name"),
        ({"subject": ""}, "subject"),
        ({"subject": "Hi\nthere"}, "subject"),
        ({"html_body": "", "text_body": ""}, "non_field_errors"),
        ({"html_body": "x" * (256 * 1024 + 1)}, "html_body"),
    ],
)
def test_create_rejects_invalid_input(auth_client, changes, field):
    response = create(auth_client, **changes)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert field in error(response)["details"]


def test_create_reports_missing_fields(auth_client):
    response = auth_client.post(URL, {}, format="json")
    assert response.status_code == 400
    assert {"name", "subject"} <= error(response)["details"].keys()


def test_a_syntax_error_returns_400_with_the_line_number(auth_client):
    response = create(auth_client, html_body="<p>\n{% if %}\n</p>")

    assert response.status_code == 400
    assert error(response)["code"] == "template_error"
    assert error(response)["details"] == {"field": "html_body", "line": 2}


def test_a_duplicate_name_is_rejected(auth_client):
    create(auth_client)
    response = create(auth_client)
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"
    assert "name" in error(response)["details"]


# --- retrieve / list -------------------------------------------------------------------------


def test_retrieve_by_name(auth_client):
    create(auth_client)
    response = auth_client.get(detail_url("order_receipt"))
    assert response.status_code == 200
    assert response.json()["version"] == 1


def test_retrieve_an_unknown_name_is_404(auth_client):
    response = auth_client.get(detail_url("nope"))
    assert response.status_code == 404
    assert error(response)["code"] == "not_found"


def test_list_shows_the_latest_version_of_each_template_newest_first(auth_client):
    create(auth_client, name="a")
    create(auth_client, name="b")
    auth_client.put(detail_url("a"), {"subject": "v2", "text_body": "v2"}, format="json")

    body = auth_client.get(URL).json()

    assert [(item["name"], item["version"]) for item in body["results"]] == [("a", 2), ("b", 1)]
    assert {"next", "previous", "results"} <= body.keys()


# --- new versions (PUT) ----------------------------------------------------------------------


def test_put_creates_a_new_version(auth_client):
    create(auth_client)

    response = auth_client.put(
        detail_url("order_receipt"),
        {"subject": "Order {{ order_id }} confirmed", "html_body": "<p>v2</p>"},
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["version"] == 2
    latest = auth_client.get(detail_url("order_receipt")).json()
    assert (latest["version"], latest["subject"]) == (2, "Order {{ order_id }} confirmed")


def test_put_on_an_unknown_name_is_404(auth_client):
    response = auth_client.put(
        detail_url("nope"), {"subject": "x", "text_body": "x"}, format="json"
    )
    assert response.status_code == 404


def test_put_validates_its_input(auth_client):
    create(auth_client)
    response = auth_client.put(detail_url("order_receipt"), {"subject": "x"}, format="json")
    assert response.status_code == 400
    assert error(response)["code"] == "validation_error"


def test_put_checks_syntax(auth_client):
    create(auth_client)
    response = auth_client.put(
        detail_url("order_receipt"), {"subject": "x", "text_body": "{{ x"}, format="json"
    )
    assert response.status_code == 400
    assert error(response)["code"] == "template_error"


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_patch_and_delete_are_not_allowed(auth_client, method):
    create(auth_client)
    response = getattr(auth_client, method)(detail_url("order_receipt"), {}, format="json")
    assert response.status_code == 405
    assert error(response)["code"] == "method_not_allowed"
