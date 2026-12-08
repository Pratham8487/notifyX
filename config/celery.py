"""The Celery app (architecture.md §4, §9).

Every CELERY_* Django setting configures it (config/settings/base.py); queues and routes come
from apps/notifications/routing.py, and tasks from each app's tasks.py. A worker runs it with,
for example:

    celery -A config worker -Q otp -n otp@%h --prefetch-multiplier=1

On Windows, run workers in Docker (rules.md §12): use `python -m celery`, and
`--pool=solo` only for debugging one task.
"""

import os

from celery import Celery

# Like wsgi.py: a server process defaults to production settings. Development sets
# DJANGO_SETTINGS_MODULE explicitly (manage.py, docker-compose.yml).
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")

app = Celery("notifyx")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
