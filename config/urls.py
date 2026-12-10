from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/notifications/", include("apps.notifications.urls")),
    path("api/v1/otp/", include("apps.otp.urls")),
    path("api/v1/", include("apps.email_templates.urls")),  # /api/v1/templates/
    path("api/v1/analytics/", include("apps.analytics.urls")),
    # Prometheus scrapes /metrics (django-prometheus). Open on the local stack; production
    # exposure is decided in Phase 6 (rules.md §9).
    path("", include("django_prometheus.urls")),
    # OpenAPI 3 schema (YAML; ?format=json for JSON) and Swagger UI. Open without a key.
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
]

# Errors outside DRF views also use the JSON error envelope (only when DEBUG is False).
handler404 = "apps.core.views.not_found"
handler500 = "apps.core.views.server_error"
