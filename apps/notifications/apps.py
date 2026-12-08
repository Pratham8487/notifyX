from django.apps import AppConfig
from django.conf import settings

from apps.notifications.retry import check_retry_cap
from apps.notifications.routing import check_matches_enums


class NotificationsConfig(AppConfig):
    name = "apps.notifications"
    # Keeps the database table prefix and migration label "notifications".
    label = "notifications"

    def ready(self):
        # Fail fast in every process that loads Django: the API, workers and manage.py.
        check_retry_cap(
            max_countdown=settings.RETRY_BACKOFF_MAX_SECONDS,
            visibility_timeout=settings.CELERY_BROKER_TRANSPORT_OPTIONS["visibility_timeout"],
        )
        check_matches_enums()
