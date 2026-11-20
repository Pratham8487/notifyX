from django.apps import AppConfig


class NotificationsConfig(AppConfig):
    name = "apps.notifications"
    # Keeps the database table prefix and migration label "notifications".
    label = "notifications"
