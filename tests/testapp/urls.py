"""Test-only URLconf, selected per test with @pytest.mark.urls("tests.testapp.urls")."""

from django.urls import path

from tests.testapp.views import WhoAmIView

urlpatterns = [
    path("whoami/", WhoAmIView.as_view()),
]
