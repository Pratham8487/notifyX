from django.apps import AppConfig

from apps.notifications.retry import check_settings
from apps.notifications.routing import check_matches_enums


class NotificationsConfig(AppConfig):
    name = "apps.notifications"
    # Keeps the database table prefix and migration label "notifications".
    label = "notifications"

    def ready(self):
        # Fail fast in every process that loads Django: the API, workers and manage.py.
        check_settings()
        check_matches_enums()
