"""Tenant isolation for every endpoint built so far (PRD FR-1.4, acceptance 4).

Another client's resource is a 404, never a 403, and is never listed or changed.
Notification endpoints are added here in task 1.6.
"""

import pytest

from apps.email_templates.models import EmailTemplate
from apps.email_templates.services import create_template

pytestmark = pytest.mark.django_db

URL = "/api/v1/templates/"
BODY = {"subject": "Secret {{ x }}", "text_body": "Secret of other-shop"}


@pytest.fixture
def foreign_template(other_client_app):
    return create_template(other_client_app, name="welcome", **BODY)


def test_another_clients_template_is_404(auth_client, foreign_template):
    response = auth_client.get(f"{URL}welcome/")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert "Secret" not in response.content.decode()


def test_another_clients_template_cannot_get_a_new_version(auth_client, foreign_template):
    response = auth_client.put(f"{URL}welcome/", {"subject": "x", "text_body": "x"}, format="json")

    assert response.status_code == 404
    assert EmailTemplate.objects.filter(name="welcome").count() == 1


def test_list_never_shows_another_clients_templates(auth_client, foreign_template):
    assert auth_client.get(URL).json()["results"] == []


def test_the_same_name_in_two_clients_stays_separate(auth_client, foreign_template):
    auth_client.post(
        URL, {"name": "welcome", "subject": "Mine", "text_body": "mine"}, format="json"
    )

    response = auth_client.get(f"{URL}welcome/")

    assert response.json()["subject"] == "Mine"
