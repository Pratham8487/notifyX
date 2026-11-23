from django.apps import AppConfig


class CoreConfig(AppConfig):
    """Shared building blocks used by every other app. It has no tables of its own."""

    name = "apps.core"
    label = "core"
