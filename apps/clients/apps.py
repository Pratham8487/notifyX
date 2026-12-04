from django.apps import AppConfig


class ClientsConfig(AppConfig):
    """Client applications (tenants) and their API keys."""

    name = "apps.clients"
    label = "clients"

    def ready(self):
        # Registers the Api-Key security scheme with drf-spectacular (apps/clients/schema.py).
        from apps.clients import schema  # noqa: F401
