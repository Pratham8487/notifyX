from django.apps import AppConfig


class ClientsConfig(AppConfig):
    """Client applications (tenants) and their API keys."""

    name = "apps.clients"
    label = "clients"
