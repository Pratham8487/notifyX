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
from celery.signals import task_postrun, task_prerun, worker_process_shutdown, worker_ready
from django.db import close_old_connections

from apps.core import logging as log_context
from apps.core import metrics

# Like wsgi.py: a server process defaults to production settings. Development sets
# DJANGO_SETTINGS_MODULE explicitly (manage.py, docker-compose.yml).
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")

app = Celery("notifyx")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Every line a task logs carries its task and notification IDs (architecture.md §14).
task_prerun.connect(log_context.bind_task)
task_postrun.connect(log_context.unbind_task)
worker_process_shutdown.connect(metrics.process_exited)

# A pool process keeps its database connection between tasks (CELERY_DB_REUSE_MAX). Like
# Django does around a request, drop it first if it is broken or older than CONN_MAX_AGE, so
# a PostgreSQL restart costs a reconnect and not a failed task.
task_prerun.connect(close_old_connections)


@worker_ready.connect
def _serve_worker_metrics(**_signal):
    """The worker's main process serves the metrics of all its pool processes."""
    from django.conf import settings

    metrics.start_metrics_server(settings.METRICS_PORT)
