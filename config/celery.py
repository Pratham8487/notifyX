"""The Celery app (architecture.md §4, §9).

Every CELERY_* Django setting configures it (config/settings/base.py); queues and routes come
from apps/notifications/routing.py, and tasks from each app's tasks.py. A worker runs it with,
for example:

    celery -A config worker -Q otp -n otp@%h --prefetch-multiplier=1

Without DJANGO_SETTINGS_MODULE a worker loads production settings (below). The compose workers
set config.settings.development; so must a worker started by hand.

On Windows, run workers in Docker (rules.md §11). For debugging one task natively:
DJANGO_SETTINGS_MODULE=config.settings.development python -m celery -A config worker -P solo
"""

import os

from celery import Celery

# Like wsgi.py: a server process defaults to production settings. Development sets
# DJANGO_SETTINGS_MODULE explicitly (manage.py, docker-compose.yml).
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")

app = Celery("notifyx")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
