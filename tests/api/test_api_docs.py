"""OpenAPI schema and Swagger UI (PRD FR-9.1; phases.md task 1.8).

/api/schema/ and /api/docs/ are open without an API key (user decision, 2026-12-04); the API
they describe still needs one. Every endpoint built so far must be listed, so a new endpoint
has to be added to EXPECTED_OPERATIONS on purpose.
"""

import pytest
from django.conf import settings
from django.core.management import call_command

SCHEMA_URL = "/api/schema/"
DOCS_URL = "/api/docs/"

EXPECTED_OPERATIONS = {
    ("/api/v1/notifications/", "get"),
    ("/api/v1/notifications/", "post"),
    ("/api/v1/notifications/{id}/", "get"),
    ("/api/v1/templates/", "get"),
    ("/api/v1/templates/", "post"),
    ("/api/v1/templates/{name}/", "get"),
    ("/api/v1/templates/{name}/", "put"),
    ("/api/v1/otp/send/", "post"),
    ("/api/v1/otp/verify/", "post"),
    ("/api/v1/analytics/", "get"),
}
HTTP_METHODS = {"get", "post", "put", "patch", "delete"}


@pytest.fixture
def schema(api_client) -> dict:
    response = api_client.get(SCHEMA_URL, {"format": "json"})
    assert response.status_code == 200, response.content
    return response.json()


def request_fields(schema: dict, path: str, method: str) -> set[str]:
    body = schema["paths"][path][method]["requestBody"]["content"]["application/json"]
    return set(component(schema, body["schema"])["properties"])


def response_fields(schema: dict, path: str, method: str, status: str) -> set[str]:
    body = schema["paths"][path][method]["responses"][status]["content"]["application/json"]
    return set(component(schema, body["schema"])["properties"])


def component(schema: dict, reference: dict) -> dict:
    name = reference["$ref"].rsplit("/", 1)[-1]
    return schema["components"]["schemas"][name]


def test_the_schema_lists_every_endpoint_built_so_far(schema):
    operations = {
        (path, method)
        for path, item in schema["paths"].items()
        for method in item
        if method in HTTP_METHODS
    }
    assert operations == EXPECTED_OPERATIONS
    assert schema["openapi"].startswith("3.")
    assert schema["info"]["title"] == "NotifyX API"


def test_every_operation_requires_the_api_key(schema):
    scheme = schema["components"]["securitySchemes"]["ApiKeyAuth"]
    assert scheme == {
        "type": "apiKey",
        "in": "header",
        "name": "Authorization",
        "description": scheme["description"],
    }
    assert "Api-Key" in scheme["description"]
    for path, method in EXPECTED_OPERATIONS:
        assert schema["paths"][path][method]["security"] == [{"ApiKeyAuth": []}], (path, method)


def test_create_notification_shows_its_input_and_the_202_answer(schema):
    path = "/api/v1/notifications/"
    assert request_fields(schema, path, "post") == {"recipient", "template", "context", "priority"}
    operation = schema["paths"][path]["post"]
    # 200 and 409 belong to the optional Idempotency-Key header (PRD FR-2.3).
    assert set(operation["responses"]) == {"200", "202", "409"}
    assert response_fields(schema, path, "post", "202") == {"id", "status", "kind", "created_at"}
    assert response_fields(schema, path, "post", "200") == {"id", "status", "kind", "created_at"}
    header = next(p for p in operation["parameters"] if p["name"] == "Idempotency-Key")
    assert (header["in"], header.get("required", False)) == ("header", False)


def test_templates_show_their_input_and_the_201_answer(schema):
    create = request_fields(schema, "/api/v1/templates/", "post")
    new_version = request_fields(schema, "/api/v1/templates/{name}/", "put")
    assert create == {"name", "subject", "html_body", "text_body"}
    assert new_version == {"subject", "html_body", "text_body"}
    for path, method in [("/api/v1/templates/", "post"), ("/api/v1/templates/{name}/", "put")]:
        assert set(schema["paths"][path][method]["responses"]) == {"201"}


def test_the_list_filters_are_documented(schema):
    parameters = {p["name"] for p in schema["paths"]["/api/v1/notifications/"]["get"]["parameters"]}
    assert {
        "status",
        "kind",
        "recipient",
        "created_after",
        "created_before",
        "cursor",
    } <= parameters


def test_the_docs_page_opens_without_an_api_key(api_client):
    response = api_client.get(DOCS_URL)

    assert response.status_code == 200
    page = response.content.decode()
    assert "swagger-ui" in page
    assert SCHEMA_URL in page


def test_a_wrong_api_key_does_not_lock_the_docs(api_client):
    api_client.credentials(HTTP_AUTHORIZATION="Api-Key nx_00000000_wrong")
    assert api_client.get(SCHEMA_URL).status_code == 200
    assert api_client.get(DOCS_URL).status_code == 200


def test_swagger_ui_is_loaded_from_a_pinned_version():
    """The page where people type their key must not run whatever `latest` is today."""
    dist = settings.SPECTACULAR_SETTINGS["SWAGGER_UI_DIST"]
    assert "@latest" not in dist
    assert dist.rsplit("@", 1)[-1].count(".") == 2  # an exact x.y.z version
    assert settings.SPECTACULAR_SETTINGS["SWAGGER_UI_FAVICON_HREF"].startswith(dist)


def test_schema_generation_has_no_warnings(tmp_path):
    """The phases.md check: `manage.py spectacular --fail-on-warn` passes."""
    call_command("spectacular", "--fail-on-warn", "--file", str(tmp_path / "schema.yml"))
    assert (tmp_path / "schema.yml").read_text(encoding="utf-8").startswith("openapi: 3.")
