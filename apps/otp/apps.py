from django.apps import AppConfig


class OtpConfig(AppConfig):
    """One-time passwords: send and verify (PRD FR-4). Their state lives in Redis db 2 only."""

    name = "apps.otp"
    label = "otp"

    def ready(self):
        from apps.otp.conf import check_settings

        # Fail fast in every process: the API, the workers and manage.py.
        check_settings()
