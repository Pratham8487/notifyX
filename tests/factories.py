"""factory-boy factories (testing-strategy.md §6).

Each factory is added with its model: NotificationFactory and NotificationAttemptFactory
(1.6), then OutboxEvent and ProviderEvent factories in their phases.
"""

import factory

from apps.clients.models import APIClient as ClientApp
from apps.clients.services import create_client
from apps.email_templates.models import EmailTemplate


class ClientAppFactory(factory.django.DjangoModelFactory):
    """Builds a client through the real service, so the key and hash are consistent.

    The plaintext key is attached as `.raw_key` (tests only).
    """

    class Meta:
        model = ClientApp

    name = factory.Sequence(lambda n: f"client-{n}")

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        client, raw_key = create_client(**kwargs)
        client.raw_key = raw_key
        return client


class EmailTemplateFactory(factory.django.DjangoModelFactory):
    """One template version. Pass `version=` to build several versions of one name."""

    class Meta:
        model = EmailTemplate

    api_client = factory.SubFactory(ClientAppFactory)
    name = factory.Sequence(lambda n: f"template_{n}")
    version = 1
    subject = "Hello {{ name }}"
    html_body = "<p>Hello {{ name }}</p>"
    text_body = "Hello {{ name }}"
