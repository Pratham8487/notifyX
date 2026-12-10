"""NotifyX's Django project package.

Loading the Celery app here makes `celery -A config` find it, and binds @shared_task to it
whenever Django loads.
"""

import os

# prometheus_client's multiprocess mode (worker containers) writes its files here; the folder
# must exist before the first metric is created, which happens while Django loads.
if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
    os.makedirs(os.environ["PROMETHEUS_MULTIPROC_DIR"], exist_ok=True)

from config.celery import app as celery_app  # noqa: E402

__all__ = ("celery_app",)
