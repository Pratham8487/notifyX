from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/notifications/", include("apps.notifications.urls")),
]

# Errors outside DRF views also use the JSON error envelope (only when DEBUG is False).
handler404 = "apps.core.views.not_found"
handler500 = "apps.core.views.server_error"
