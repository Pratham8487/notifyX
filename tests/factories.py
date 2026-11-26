"""factory-boy factories (testing-strategy.md §6).

Each factory is added with its model: NotificationAttempt and OutboxEvent (Phase 4) and
ProviderEvent (Phase 5) come in their phases.
"""

import factory

from apps.clients.models import APIClient as ClientApp
from apps.clients.services import create_client
from apps.email_templates.models import EmailTemplate
from apps.notifications.models import Notification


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


class NotificationFactory(factory.django.DjangoModelFactory):
    """A stored notification. Its template belongs to the same client.

    Writes the row directly (no rendering, any `status`), for tests that need a given state.
    Use services.create_notification to test the real create path.
    """

    class Meta:
        model = Notification

    api_client = factory.SubFactory(ClientAppFactory)
    template = factory.SubFactory(
        EmailTemplateFactory, api_client=factory.SelfAttribute("..api_client")
    )
    recipient = factory.Sequence(lambda n: f"user{n}@example.com")
    context = factory.LazyFunction(lambda: {"name": "Asha"})
