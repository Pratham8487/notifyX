from django.apps import AppConfig


class AnalyticsConfig(AppConfig):
    """Read-only summaries of a client's notifications (PRD FR-8.1). No tables of its own."""

    name = "apps.analytics"
    label = "analytics"
