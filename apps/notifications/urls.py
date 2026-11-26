"""Notification API routes, mounted at /api/v1/notifications/ by config/urls.py."""

from rest_framework.routers import SimpleRouter

from apps.notifications.views import NotificationViewSet

app_name = "notifications"

router = SimpleRouter()
router.register("", NotificationViewSet, basename="notification")

urlpatterns = router.urls
