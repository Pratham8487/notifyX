"""Shared pytest setup: layer markers, Redis isolation and common fixtures.

The Celery pytest plugin arrives in Phase 2.

Name clash: `api_client` is DRF's test client; NotifyX's APIClient model is `client_app`.
"""

import os

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.clients.services import create_client
from apps.providers.fake import FakeProvider
from apps.providers.registry import get_provider
from tests.factories import EmailTemplateFactory
from tests.helpers import flush_test_redis, layer_of

LAYERS = frozenset({"unit", "api", "integration", "security", "reliability", "e2e"})

# Layers whose tests may touch Redis: their test databases are flushed before every test.
REDIS_LAYERS = frozenset({"api", "integration", "security", "reliability"})


def pytest_collection_modifyitems(config, items):
    """Mark each test with its layer (from its folder) and skip e2e without a running stack."""
    e2e_enabled = bool(os.environ.get("E2E_BASE_URL"))
    for item in items:
        layer = layer_of(item.path)
        if layer in LAYERS:
            item.add_marker(getattr(pytest.mark, layer))
        if layer == "e2e" and not e2e_enabled:
            item.add_marker(
                pytest.mark.skip(reason="E2E_BASE_URL not set; compose stack not running")
            )


@pytest.fixture(autouse=True)
def clean_test_redis(request):
    """Flush Redis test databases 10-12 before each api/integration/security/reliability test.

    Refuses any database below 10 (see tests.helpers.assert_test_redis_db).
    """
    if layer_of(request.node.path) in REDIS_LAYERS:
        flush_test_redis(
            settings.CELERY_BROKER_URL,
            settings.CACHES["default"]["LOCATION"],
            settings.REDIS_OTP_URL,
        )


@pytest.fixture
def api_client():
    """Unauthenticated DRF test client (not NotifyX's APIClient model)."""
    return APIClient()


def _client_with_raw_key(name: str):
    client, raw_key = create_client(name)
    client.raw_key = raw_key  # available only in tests; NotifyX stores just the hash
    return client


@pytest.fixture
def client_app(db):
    """A registered client application (tenant), with `.raw_key` for tests."""
    return _client_with_raw_key("test-shop")


@pytest.fixture
def other_client_app(db):
    """A second tenant, for isolation tests."""
    return _client_with_raw_key("other-shop")


@pytest.fixture
def auth_client(api_client, client_app):
    """DRF test client authenticated as client_app."""
    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {client_app.raw_key}")
    return api_client


@pytest.fixture
def order_receipt_template(client_app):
    """Version 1 of client_app's `order_receipt` template (testing-strategy.md §6)."""
    return EmailTemplateFactory(
        api_client=client_app,
        name="order_receipt",
        subject="Your order {{ order_id }}",
        html_body="<p>Hi {{ customer_name }}, you paid {{ amount }}.</p>",
        text_body="Hi {{ customer_name }}, you paid {{ amount }}.",
    )


@pytest.fixture
def fake_provider():
    """The FakeProvider instance deliver() uses (EMAIL_PROVIDER = "fake"), cleared first."""
    provider = get_provider()
    assert isinstance(provider, FakeProvider), "test settings must use the fake provider"
    provider.reset()
    return provider


@pytest.fixture
def notification_payload():
    """A valid POST /api/v1/notifications/ body for order_receipt_template."""
    return {
        "recipient": "user@example.com",
        "template": "order_receipt",
        "priority": "normal",
        "context": {"customer_name": "John", "order_id": "ORD-1001", "amount": 2500},
    }
