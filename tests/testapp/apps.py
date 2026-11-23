from django.apps import AppConfig


class TestAppConfig(AppConfig):
    """Test-only app (installed by config/settings/test.py, never in production).

    Gives the apps.core abstract models and base classes a concrete model to test against.
    It has no migrations folder, so the test database creates its table directly.
    """

    name = "tests.testapp"
    label = "testapp"
