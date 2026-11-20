"""Notification API routes, mounted at /api/v1/notifications/.

The real endpoints arrive in Phase 1 task 1.6.
"""

from django.urls import URLPattern, URLResolver

app_name = "notifications"

urlpatterns: list[URLPattern | URLResolver] = []
