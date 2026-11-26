"""factory-boy factories (testing-strategy.md §6).

Each factory is added with its model: EmailTemplateFactory (1.5), NotificationFactory and
NotificationAttemptFactory (1.6), then OutboxEvent and ProviderEvent factories in their phases.
"""

import factory

from apps.clients.models import APIClient as ClientApp
from apps.clients.services import create_client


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
