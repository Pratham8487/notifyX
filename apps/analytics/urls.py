"""Analytics API route, mounted at /api/v1/analytics/ by config/urls.py."""

from django.urls import path

from apps.analytics.views import AnalyticsView

app_name = "analytics"

urlpatterns = [
    path("", AnalyticsView.as_view(), name="summary"),
]
