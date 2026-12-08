"""NotifyX's Django project package.

Loading the Celery app here makes `celery -A config` find it, and binds @shared_task to it
whenever Django loads.
"""

from config.celery import app as celery_app

__all__ = ("celery_app",)
