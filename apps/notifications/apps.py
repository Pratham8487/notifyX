from django.apps import AppConfig

from apps.core import metrics
from apps.notifications import routing
from apps.notifications.enums import Kind, Priority
from apps.notifications.retry import check_settings


class NotificationsConfig(AppConfig):
    name = "apps.notifications"
    # Keeps the database table prefix and migration label "notifications".
    label = "notifications"

    def ready(self):
        # Fail fast in every process that loads Django: the API, workers and manage.py.
        check_settings()
        routing.check_matches_enums()
        metrics.initialize(
            queues=[queue.name for queue in routing.TASK_QUEUES],
            kinds=Kind.values,
            priorities=Priority.values,
        )
